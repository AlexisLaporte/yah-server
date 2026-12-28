"""Connexions à PostgreSQL et migrations.

Les migrations sont les fichiers yah/migrations/<AAAA-MM-JJ-HHMM>_<nom>.sql, appliquées
dans l'ordre de leur nom et notées dans schema_migrations.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg.rows import dict_row, tuple_row
from psycopg_pool import ConnectionPool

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
    puis ré-accorde au rôle applicatif ses droits, et rien d'autre ; rend leurs noms."""
    with conn.transaction():
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())")
    done = {row[0] for row in conn.cursor(row_factory=tuple_row).execute("SELECT name FROM schema_migrations")}
    applied = []
    for one in migration_files(schema):
        if one.name in done:
            continue
        with conn.transaction():
            conn.execute(one.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (one.name,))
        applied.append(one.name)
    with conn.transaction():
        grants.apply(conn, app_role, schema.tables, schema.sequences)
    return applied


def pending(conn: psycopg.Connection, schema: Schema = SPACE) -> list[str]:
    """Les migrations pas encore passées : le service ne démarre pas en retard sur son schéma."""
    done = {row[0] for row in conn.cursor(row_factory=tuple_row).execute("SELECT name FROM schema_migrations")}
    return [one.name for one in migration_files(schema) if one.name not in done]


def make_pool(url: str) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=8, kwargs={"row_factory": dict_row}, configure=prepare, open=True)


def prepare(conn: psycopg.Connection) -> None:
    """Sans compilation des requêtes : PostgreSQL y passerait plus d'une seconde pour des lectures de quelques dizaines de millisecondes."""
    conn.execute("SET jit = off")
    conn.commit()
