"""Connexions à PostgreSQL et migrations.

Les migrations sont les fichiers yah/migrations/<AAAA-MM-JJ-HHMM>_<nom>.sql, appliquées
dans l'ordre de leur nom et notées dans schema_migrations.
"""
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg.rows import dict_row, tuple_row
from psycopg_pool import ConnectionPool, PoolTimeout

from . import grants

MIGRATIONS = Path(__file__).parent / "migrations"
MIGRATION_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}_[a-z0-9_]+\.sql$")


@dataclass(frozen=True)
class Schema:
    """Une sorte de base : ses migrations, et les droits du rôle applicatif sur ses tables."""
    migrations: Path = MIGRATIONS
    tables: grants.Rights = field(default_factory=lambda: grants.GRANTS)
    sequences: dict[str, tuple[str, ...]] = field(default_factory=lambda: grants.SEQUENCES)


# Celle d'un espace. L'autre est le commun (commons/__init__.py).
SPACE = Schema()


def migration_files(schema: Schema = SPACE) -> list[Path]:
    files = sorted(schema.migrations.glob("*.sql"))
    for one in files:
        if not MIGRATION_NAME.fullmatch(one.name):
            raise RuntimeError(f"migration mal nommée : {one.name} (attendu AAAA-MM-JJ-HHMM_nom.sql)")
    stamps = [one.name.split("_", 1)[0] for one in files]
    if len(stamps) != len(set(stamps)):
        raise RuntimeError(f"deux migrations portent la même date et heure : {stamps}")
    return files


def migrate(conn: psycopg.Connection, app_role: str, schema: Schema = SPACE) -> list[str]:
    """Sous le propriétaire : applique les migrations manquantes, chacune dans sa transaction,
    puis ré-accorde au rôle applicatif ses droits, et rien d'autre ; rend leurs noms. Une base où une version plus récente est
    passée est admise : c'est ainsi qu'on revient en arrière."""
    with conn.transaction():
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())")
    done = {row[0] for row in conn.cursor(row_factory=tuple_row).execute("SELECT name FROM schema_migrations")}
    applied, files = [], migration_files(schema)
    for one in files:
        if one.name in done:
            continue
        with conn.transaction():
            conn.execute(one.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (one.name,))
        applied.append(one.name)
    with conn.transaction():
        grants.apply(conn, app_role, schema.tables, schema.sequences, is_ahead=any(name > files[-1].name for name in done))
    return applied


class Hold:
    """La base pour ce service seul : deux services s'écraseraient l'un l'autre (repères, horloge). Un verrou vit avec sa connexion ; l'horloge
    (recall.py) la vérifie à chaque passage."""

    def __init__(self, url: str, wait_s: float = 15.0):
        """L'ancien service a `wait_s` pour finir de s'arrêter."""
        self.url = url
        until = time.monotonic() + wait_s
        while not self.take():
            if time.monotonic() >= until:
                raise RuntimeError("un autre service yah tient déjà cette base : l'arrêter d'abord")
            time.sleep(0.5)

    def take(self) -> bool:
        self.conn = psycopg.connect(self.url, autocommit=True, row_factory=tuple_row, application_name="yah : service", connect_timeout=5)
        is_held = self.conn.execute("SELECT pg_try_advisory_lock(hashtext('yah : service'))").fetchone()[0]
        if not is_held:
            self.conn.close()
        return is_held

    def is_kept(self) -> bool:
        """Faux : un autre service a pris la base pendant une coupure. Une base muette lève une erreur : à redemander."""
        try:
            self.conn.execute("SELECT 1")
            return True
        except psycopg.OperationalError:
            self.conn.close()
            return self.take()

    def close(self) -> None:
        self.conn.close()


# Ce que lève une base occupée : la requête est à refaire.
BUSY = (psycopg.errors.LockNotAvailable, psycopg.errors.QueryCanceled, PoolTimeout)


def pending(conn: psycopg.Connection, schema: Schema = SPACE) -> list[str]:
    """Les migrations pas encore passées : le service ne démarre pas en retard sur son schéma."""
    done = {row[0] for row in conn.cursor(row_factory=tuple_row).execute("SELECT name FROM schema_migrations")}
    return [one.name for one in migration_files(schema) if one.name not in done]


def make_pool(url: str) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=8, timeout=10, kwargs={"row_factory": dict_row}, configure=prepare, open=True)


def prepare(conn: psycopg.Connection) -> None:
    """Sans compilation des requêtes : PostgreSQL y passerait plus d'une seconde pour des lectures de quelques dizaines de millisecondes.
    Rien n'attend sans fin : ni un verrou, ni une requête."""
    conn.execute("SET jit = off")
    conn.execute("SET lock_timeout = '10s'")
    conn.execute("SET statement_timeout = '30s'")
    conn.commit()
