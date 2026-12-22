"""Les textes versionnés, en ajout seul : le brief et l'en cours d'un groupe, la fiche d'un rôle. Ici, leur
lecture et l'ajout d'une version ; qui a le droit de les écrire est dans texts.py.
"""
from fastapi import HTTPException

from .auth import Author
from .routes.versions import check_group
from .rules import TRANSVERSE, is_short, key, ms

# Le verrou de l'organigramme : acteurs et groupes s'écrivent un à la fois.
CHART = "organigramme"
LABELS = {"brief": "brief", "chantier": "en cours"}

DOCUMENT_COLUMNS = """group_name, kind, name, name_key, version, seq, body, deleted,
                      author_machine, author_role, author_session, at"""
LIVE = """SELECT * FROM (SELECT DISTINCT ON (group_name, kind, name_key) * FROM documents
                        ORDER BY group_name, kind, name_key, version DESC) last"""


class Text:
    """Un texte : (groupe, genre, nom). Le nom est vide pour les textes du groupe lui-même, le
    rôle pour une fiche de rôle (clé : minuscules, NFC)."""

    def __init__(self, group: str, kind: str, name: str = ""):
        check_group(group)
        if group == TRANSVERSE and kind != "role":
            raise HTTPException(404, f"le groupe « {TRANSVERSE} » (rôles transverses) n'a que des fiches de rôle")
        if kind == "role" and not is_short(name):
            raise HTTPException(404, "nom de rôle invalide : 80 caractères au plus, lettres, chiffres, espace et « _.@- »")
        self.group, self.kind, self.name = group, kind, name
        self.name_key = key(name) if kind == "role" else name

    @property
    def label(self) -> str:
        if self.kind == "role":
            return f"fiche du rôle « {self.name} »"
        return f"{LABELS[self.kind]} du groupe « {self.group} »"

    @property
    def lock(self) -> str:
        return f"role/{self.name_key}" if self.kind == "role" else f"{self.group}/{self.kind}"

    def latest(self, conn) -> dict | None:
        return conn.execute(
            """SELECT * FROM documents WHERE group_name = %s AND kind = %s AND name_key = %s
               ORDER BY version DESC LIMIT 1""",
            (self.group, self.kind, self.name_key),
        ).fetchone()

    def live(self, conn) -> dict | None:
        """La version en vigueur, None si le texte n'existe pas ou plus."""
        row = self.latest(conn)
        return None if row is None or row["deleted"] else row


def lock(conn, *names: str) -> None:
    """Prend ces verrous jusqu'à la fin de la transaction, dans un ordre fixe (l'organigramme d'abord) :
    deux écritures croisées ne s'attendent pas l'une l'autre."""
    for name in sorted(set(names), key=lambda one: (one != CHART, one)):
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (name,))


def append(conn, text: Text, body: str | None, author: Author) -> dict:
    """Une nouvelle version (`body` None : supprimée). Les versions d'une fiche de rôle se suivent
    d'un groupe à l'autre : un rôle déplacé ne repasse jamais par un numéro déjà lu."""
    last = conn.execute(
        """SELECT coalesce(max(version), 0) AS version FROM documents
           WHERE kind = %s AND name_key = %s AND (kind = 'role' OR group_name = %s)""",
        (text.kind, text.name_key, text.group)).fetchone()["version"]
    return conn.execute(
        """INSERT INTO documents (group_name, kind, name, name_key, version, body, deleted,
                                  author_machine, author_role, author_session)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
        (text.group, text.kind, text.name, text.name_key, last + 1, body, body is None,
         author.machine, author.role, author.session or author.surface)).fetchone()


def check_version(expected: int, live: int) -> None:
    if expected != live:
        raise HTTPException(412, f"version en vigueur : {live or 'aucune'} ; relire avant d'écrire")


def public(row: dict, with_body: bool = True) -> dict:
    out = {
        "group": row["group_name"],
        "kind": row["kind"],
        "version": row["version"],
        "seq": row["seq"],
        "deleted": row["deleted"],
        "author": {"machine": row["author_machine"], "role": row["author_role"], "session": row["author_session"]},
        "at": ms(row["at"]),
    }
    if row["kind"] == "role":
        out["role"] = row["name"]
    if with_body:
        out["body"] = row["body"]
    return out
