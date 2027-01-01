"""L'historique : ce que les rôles et la personne ont reçu et traité, les demandes closes et les infos, du plus
récent au plus ancien (docs/api.md). Lu par pages, filtré, et cherché par mots dans les sujets et les messages.

Une demande y est à l'heure de sa clôture, une info à celle de son envoi ; rouverte, une demande en sort.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from . import threads
from .rules import PERSON

AT = "coalesce(t.closed_at, t.created_at)"
PAST = "(t.kind = 'info' OR t.closed_at IS NOT NULL)"
# Ce qui passe par la personne, ce qu'un rôle s'est donné, et le reste : entre les rôles.
FAMILIES = ("roles", "person", "self")
FAMILY = f"""CASE WHEN t.author_key = '{PERSON}' OR t.assignee_key = '{PERSON}' OR t.dest_key = '{PERSON}' THEN 'person'
                  WHEN t.author_key = t.assignee_key THEN 'self' ELSE 'roles' END"""
# Le projet d'un fil : celui de qui fait le travail ou reçoit l'info ; adressé à la personne, celui de l'auteur.
HOME = f"""CASE WHEN t.assignee_key <> '{PERSON}' THEN coalesce(assignee.group_name, '_')
                WHEN t.dest_group IS NOT NULL THEN t.dest_group
                WHEN t.dest_key <> '{PERSON}' THEN coalesce(dest.group_name, '_')
                WHEN author.kind = 'role' THEN coalesce(author.group_name, '_') END"""

# Les mêmes lettres que search_words (migrations/2026-12-23-1100_init.sql).
PLAIN = str.maketrans("àâäáãåçéèêëíìîïñóòôöõúùûüýÿÀÂÄÁÃÅÇÉÈÊËÍÌÎÏÑÓÒÔÖÕÚÙÛÜÝŸ/_",
                      "aaaaaaceeeeiiiinooooouuuuyyaaaaaaceeeeiiiinooooouuuuyy  ")
MAX_WORDS = 10
# De part et d'autre du mot trouvé.
AROUND = 70
# Le repère d'une page, tel que cursor_of l'écrit.
CURSOR = r"^\d{1,17}-\d{1,18}$"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MICROSECOND = timedelta(microseconds=1)


def plain(text: str) -> str:
    return text.translate(PLAIN).lower()


@dataclass(frozen=True)
class Wanted:
    """Ce qu'on cherche. `reader` : les clés des acteurs aux fils desquels on s'en tient (None : tous) ;
    `actor` : la clé d'un participant ; `since`, `until` : des millisecondes."""
    reader: frozenset[str] | None = None
    q: str = ""
    family: str | None = None
    group: str | None = None
    actor: str | None = None
    status: str | None = None
    since: int | None = None
    until: int | None = None
    # Les demandes seules, sans les infos.
    is_task: bool = False


TAKES_PART = "EXISTS (SELECT 1 FROM thread_reads r WHERE r.thread_id = t.id AND r.actor_key = ANY(%s))"
# Un mot se trouve dans le sujet, dans un message, ou dans le nom d'un rôle du fil.
HAS_WORD = """(t.id IN (SELECT id FROM threads WHERE search_words(subject) @@ plainto_tsquery('pg_catalog.french', %s)
                       UNION SELECT thread_id FROM thread_messages WHERE search_words(text) @@ plainto_tsquery('pg_catalog.french', %s))
              OR search_words(concat_ws(' ', t.author_key, t.assignee_key, t.dest_key)) @@ plainto_tsquery('pg_catalog.french', %s))"""
# Un nombre est aussi la fin d'un numéro de fil (« n° 852 »), ou le numéro d'un de ses messages.
HAS_NUMBER = "(t.id::text LIKE %s OR t.id IN (SELECT thread_id FROM thread_messages WHERE id::text = %s))"


def words_of(q: str) -> list[str]:
    return plain(q).split()[:MAX_WORDS]


def has_all(words: list[str], *said: str | None) -> bool:
    hay = plain(" ".join(filter(None, said)))
    return all(word in hay for word in words)


def excerpt(body: str, words: list[str]) -> str | None:
    """`plain` remplace chaque lettre par une seule, sauf de rares majuscules : le texte peut glisser d'un caractère, jamais manquer."""
    line = " ".join(body.split())
    at = min((where for word in words if (where := plain(line).find(word)) >= 0), default=None)
    if at is None:
        return None
    start, end = max(0, at - AROUND), at + AROUND
    return ("…" if start else "") + line[start:end].strip() + ("…" if end < len(line) else "")


def passages(conn, numbers: list[int], q: str) -> dict[int, str]:
    """Par fil, le passage de son dernier message où se trouve un de ces mots."""
    words = words_of(q)
    if not words or not numbers:
        return {}
    rows = conn.execute("SELECT thread_id, text FROM thread_messages WHERE thread_id = ANY(%s) AND text IS NOT NULL ORDER BY id", (numbers,)).fetchall()
    return {row["thread_id"]: found for row in rows if (found := excerpt(row["text"], words))}


def matching(conn, q: str) -> tuple[str, list]:
    """Les fils où se trouvent tous ces mots ; ceux que la langue ignore (« le », « de ») ne comptent pas."""
    kept = [row["word"] for row in conn.execute(
        """SELECT word FROM unnest(%s::text[]) WITH ORDINALITY AS w (word, rank)
           WHERE numnode(plainto_tsquery('pg_catalog.french', word)) > 0 ORDER BY rank""", (words_of(q),)).fetchall()]
    if not kept:
        return "false", []
    parts, params = [], []
    for word in kept:
        part, given = HAS_WORD, [word] * 3
        if word.isdecimal():
            part, given = f"({HAS_WORD} OR {HAS_NUMBER})", [*given, f"%{word}", word]
        parts.append(part)
        params += given
    return " AND ".join(parts), params


def still_open(conn, q: str, limit: int) -> list[dict]:
    """Les demandes ouvertes où se trouvent ces mots (lignes de threads.select), la plus récente d'abord ; celle dont le
    numéro finit par le nombre cherché passe devant."""
    where, params = matching(conn, q)
    rows = threads.select(conn, f"t.status = 'ouverte' AND {where}", tuple(params), "t.id DESC", limit)
    ends = tuple(word for word in words_of(q) if word.isdecimal())
    return sorted(rows, key=lambda row: not (ends and str(row["id"]).endswith(ends)))


def conditions(conn, wanted: Wanted) -> tuple[str, list]:
    parts, params = [PAST], []
    for part, value in (
            (TAKES_PART, None if wanted.reader is None else list(wanted.reader)),
            (TAKES_PART, None if wanted.actor is None else [wanted.actor]),
            (f"{FAMILY} = %s", wanted.family), (f"{HOME} = %s", wanted.group), ("t.status = %s", wanted.status),
            (f"{AT} >= to_timestamp(%s / 1000.0)", wanted.since), (f"{AT} < to_timestamp(%s / 1000.0)", wanted.until)):
        if value is not None:
            parts.append(part)
            params.append(value)
    if wanted.is_task:
        parts.append("t.kind = 'demande'")
    if wanted.q.strip():
        part, given = matching(conn, wanted.q)
        parts.append(part)
        params += given
    return " AND ".join(parts), params


def cursor_of(row: dict) -> str:
    return f"{((row['closed_at'] or row['created_at']) - EPOCH) // MICROSECOND}-{row['id']}"


def page(conn, wanted: Wanted, limit: int, before: str | None = None) -> tuple[list[dict], str | None]:
    """Les fils (lignes de threads.select) et le repère de la page suivante, None à la fin. `before` : ce
    repère, `<microsecondes>-<numéro>`, déjà vérifié."""
    where, params = conditions(conn, wanted)
    if before is not None:
        at, number = map(int, before.split("-"))
        where += f" AND ({AT}, t.id) < (%s, %s)"
        params += [EPOCH + at * MICROSECOND, number]
    rows = threads.select(conn, where, tuple(params), f"{AT} DESC, t.id DESC", limit + 1)
    return rows[:limit], cursor_of(rows[limit - 1]) if len(rows) > limit else None


def count(conn, wanted: Wanted) -> int:
    where, params = conditions(conn, wanted)
    return conn.execute(f"SELECT count(*) AS n FROM threads t {threads.NAMES} WHERE {where}", params).fetchone()["n"]


def tally(conn, wanted: Wanted) -> dict[tuple[str, str | None], int]:
    """Combien de fils, par famille et par projet, sans tenir compte de ceux que `wanted` demande."""
    where, params = conditions(conn, replace(wanted, family=None, group=None))
    return {(row["family"], row["home"]): row["n"] for row in conn.execute(
        f"SELECT {FAMILY} AS family, {HOME} AS home, count(*) AS n FROM threads t {threads.NAMES} WHERE {where} GROUP BY 1, 2",
        params).fetchall()}


def homes(conn, rows: list[dict]) -> dict[int, str | None]:
    """Par fil, son projet."""
    return {row["id"]: row["home"] for row in conn.execute(
        f"SELECT t.id, {HOME} AS home FROM threads t {threads.NAMES} WHERE t.id = ANY(%s)", ([row["id"] for row in rows],)).fetchall()}


def said(conn, rows: list[dict]) -> dict[int, str | None]:
    """Par fil, ce qui s'en retient : le texte de la clôture, ou celui de l'info."""
    infos = [row["id"] for row in rows if row["kind"] == "info"]
    texts = {row["id"]: row["text"] for row in conn.execute(
        "SELECT id, text FROM thread_messages WHERE id = ANY(%s)", (infos,)).fetchall()}
    return texts | threads.results(conn, [row["id"] for row in rows if row["kind"] == "demande"])
