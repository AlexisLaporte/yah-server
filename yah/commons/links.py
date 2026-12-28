"""Qui a le droit de demander quoi à qui. Pas encore branché : aucune page ne s'en sert.

1. Sans lien accepté des deux côtés, rien ne passe ; chacun le coupe quand il veut.
2. Lié, chacun peut demander à l'autre personne. Pour nommer un de ses rôles, il faut que cette personne l'ait ouvert, un par un.
3. Dans les deux cas, la demande attend la personne : elle seule la passe à une de ses sessions.
4. Une session ne demande rien à l'extérieur seule : la personne de cette session relit d'abord.

Le texte d'une autre personne ne vaut jamais accord. Ce module ne montre ni un rôle non ouvert, ni à qui une demande a été passée.
"""
import datetime
from dataclasses import dataclass

from fastapi import HTTPException

from ..locks import lock
from ..rules import PERSON, Refused, check_text, is_line, is_short, key

TITLE_MAX = 120


@dataclass(frozen=True)
class Asking:
    """Une demande à une autre personne. `by_role` : la session qui la propose ; `role` : celui des rôles de l'autre qu'elle vise."""
    dest: int
    title: str
    text: str | None = None
    role: str | None = None
    due: datetime.date | None = None
    by_role: str | None = None


def begin(conn) -> None:
    """Un geste à la fois : un lien coupé ne laisse pas passer la demande qui le croise."""
    lock(conn, "commons")


# ---------- Le lien ----------

def ask_link(conn, me: int, other: int) -> int:
    if me == other or conn.execute("SELECT 1 FROM accounts WHERE id = %s AND closed_at IS NULL", (other,)).fetchone() is None:
        raise Refused("aucune autre personne à ce compte")
    if between(conn, me, other) is not None:
        raise HTTPException(409, "vous êtes déjà liés, ou l'un des deux attend la réponse de l'autre")
    return conn.execute("INSERT INTO links (asker, asked) VALUES (%s, %s) RETURNING id", (me, other)).fetchone()["id"]


def accept(conn, me: int, link: int) -> None:
    row = mine(conn, me, link)
    if row["asked"] != me:
        raise HTTPException(403, "c'est à l'autre personne d'accepter")
    if row["accepted_at"]:
        raise HTTPException(409, "ce lien est déjà accepté")
    conn.execute("UPDATE links SET accepted_at = now() WHERE id = %s", (link,))


def cut(conn, me: int, link: int) -> None:
    """Refuser, retirer ou couper. Ce que chacun avait ouvert se referme ; ce qui n'a pas été passé à une session est retiré."""
    mine(conn, me, link)
    conn.execute("UPDATE links SET cut_at = now(), cut_by = %s WHERE id = %s", (me, link))
    conn.execute("DELETE FROM openings WHERE link_id = %s", (link,))
    conn.execute("UPDATE requests SET status = 'retiree', closed_at = now() WHERE link_id = %s AND status IN ('a_relire', 'recue')", (link,))


def mine(conn, me: int, link: int) -> dict:
    row = conn.execute("SELECT * FROM links WHERE id = %s AND %s IN (asker, asked) AND cut_at IS NULL", (link, me)).fetchone()
    if row is None:
        raise HTTPException(404, "aucun lien ouvert à ce numéro")
    return row


def between(conn, one: int, other: int) -> dict | None:
    return conn.execute("SELECT * FROM links WHERE cut_at IS NULL AND ((asker, asked) = (%s, %s) OR (asker, asked) = (%s, %s))",
                        (one, other, other, one)).fetchone()


def accepted(conn, me: int, link: int) -> dict:
    row = mine(conn, me, link)
    if row["accepted_at"] is None:
        raise HTTPException(409, "ce lien n'est pas encore accepté")
    return row


# ---------- Les rôles ouverts ----------

def open_roles(conn, me: int, link: int, roles: list[str]) -> None:
    """Les rôles de `me` que l'autre peut nommer : cette liste, et elle seule."""
    accepted(conn, me, link)
    for role in roles:
        if not is_short(role) or key(role) == PERSON:
            raise Refused(f"« {role} » n'est pas un nom de rôle")
    conn.execute("DELETE FROM openings WHERE link_id = %s AND owner = %s", (link, me))
    for role_key in {key(role) for role in roles}:
        conn.execute("INSERT INTO openings (link_id, owner, role_key) VALUES (%s, %s, %s)", (link, me, role_key))


def opened_to(conn, me: int, link: int) -> list[str]:
    """Les rôles de l'autre que `me` peut nommer."""
    mine(conn, me, link)
    return [row["role_key"] for row in conn.execute(
        "SELECT role_key FROM openings WHERE link_id = %s AND owner <> %s ORDER BY role_key", (link, me))]


# ---------- Les demandes ----------

def ask(conn, me: int, new: Asking) -> int:
    row = between(conn, me, new.dest)
    if row is None or row["accepted_at"] is None:
        raise HTTPException(403, "aucun lien accepté avec cette personne : invite-la d'abord")
    if not is_line(new.title, TITLE_MAX):
        raise Refused(f"le titre tient en une ligne de {TITLE_MAX} caractères : mets la suite dans le détail")
    if new.text is not None:
        check_text(new.text, "détail")
    check_open(conn, me, row["id"], new.role)
    return conn.execute(
        """INSERT INTO requests (link_id, author, author_role, dest, dest_role, title, text, due, status, sent_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s THEN NULL ELSE now() END) RETURNING id""",
        (row["id"], me, new.by_role, new.dest, new.role and key(new.role), new.title, new.text, new.due,
         "a_relire" if new.by_role else "recue", new.by_role is not None)).fetchone()["id"]


def check_open(conn, me: int, link: int, role: str | None) -> None:
    # Le même refus, que le rôle existe ou non : ce qui n'est pas ouvert ne se devine pas.
    if role is not None and key(role) not in opened_to(conn, me, link):
        raise HTTPException(403, f"« {role} » ne t'est pas ouvert : adresse-toi à la personne")


def release(conn, me: int, number: int) -> None:
    """La personne laisse partir ce que sa session propose. Un rôle refermé entre-temps l'arrête."""
    row = asked_by(conn, me, number, "a_relire")
    check_open(conn, me, accepted(conn, me, row["link_id"])["id"], row["dest_role"])
    conn.execute("UPDATE requests SET status = 'recue', sent_at = now() WHERE id = %s", (number,))


def withdraw(conn, me: int, number: int) -> None:
    asked_by(conn, me, number, "a_relire", "recue")
    conn.execute("UPDATE requests SET status = 'retiree', closed_at = now() WHERE id = %s", (number,))


def pass_to(conn, me: int, number: int, role: str) -> dict:
    """La destinataire la passe à une de ses sessions, celle demandée ou une autre ; à elle seule de l'écrire dans son espace."""
    row = received(conn, me, number, "recue")
    conn.execute("UPDATE requests SET status = 'transmise', passed_to = %s WHERE id = %s", (key(role), number))
    return row


def close(conn, me: int, number: int, status: str, result: str | None) -> None:
    """Faite, ou refusée, par la personne à qui elle est adressée."""
    if status not in ("faite", "refusee"):
        raise Refused("faite ou refusée")
    if result is not None:
        check_text(result, "réponse")
    received(conn, me, number, "recue", "transmise")
    conn.execute("UPDATE requests SET status = %s, result = %s, closed_at = now() WHERE id = %s", (status, result, number))


def asked_by(conn, me: int, number: int, *statuses: str) -> dict:
    return expect(conn.execute("SELECT * FROM requests WHERE id = %s AND author = %s", (number, me)).fetchone(), number, statuses)


def received(conn, me: int, number: int, *statuses: str) -> dict:
    """Ce qui attend encore la relecture de l'autre côté n'existe pas pour elle."""
    return expect(conn.execute("SELECT * FROM requests WHERE id = %s AND dest = %s AND sent_at IS NOT NULL", (number, me)).fetchone(),
                  number, statuses)


def expect(row: dict | None, number: int, statuses: tuple[str, ...]) -> dict:
    if row is None:
        raise HTTPException(404, f"aucune demande n° {number}")
    if row["status"] not in statuses:
        raise HTTPException(409, "elle a changé entre-temps : recharge la page")
    return row


def visible(conn, me: int) -> list[dict]:
    """Ce qu'elle a demandé et ce qui lui est arrivé. À qui l'autre l'a passée reste chez l'autre."""
    rows = conn.execute("SELECT * FROM requests WHERE author = %(me)s OR (dest = %(me)s AND sent_at IS NOT NULL) ORDER BY id", {"me": me}).fetchall()
    return [row if row["dest"] == me else {**row, "passed_to": None} for row in rows]
