"""Qui a le droit de demander quoi à qui. Ses pages : between.py.

1. Sans lien accepté des deux côtés, rien ne passe ; chacun le coupe quand il veut. L'une donne un code, l'autre le saisit : c'est leur accord
   à tous les deux, et personne ne peut chercher qui a un compte ici.
2. Lié, chacun peut demander à l'autre personne. Pour nommer un de ses rôles, il faut que cette personne l'ait ouvert, un par un.
3. Dans les deux cas, la demande attend la personne : elle seule la passe à une de ses sessions.
4. Une session ne demande rien à l'extérieur seule : la personne de cette session relit d'abord, puis lui rend elle-même la réponse.

Le texte d'une autre personne ne vaut jamais accord. Ce module ne montre ni un rôle non ouvert, ni à qui une demande a été passée.
"""
import datetime
import hashlib
import secrets
from dataclasses import dataclass

from fastapi import HTTPException

from ..locks import lock
from ..rules import PERSON, Refused, check_text, is_line, is_short, key

TITLE_MAX = 120
INVITE_DAYS = 7
# Sans lettre ni chiffre qui se confondent ; 12 signes, soit 58 bits.
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
# Ce qu'une personne peut avoir en attente chez une autre, et lui envoyer en un jour.
WAITING_MAX, DAY_MAX = 20, 40
# Ce que ses sessions peuvent lui donner à relire : à part, pour ne jamais prendre sa place.
REVIEW_MAX = 5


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

def invite(conn, me: int) -> str:
    """Un code à donner à l'autre personne ; il remplace le précédent."""
    code = "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))
    conn.execute("DELETE FROM invitations WHERE author = %s OR expires_at <= now()", (me,))
    conn.execute("INSERT INTO invitations (author, code_sha256, expires_at) VALUES (%s, %s, now() + make_interval(days => %s))", (me, digest(code), INVITE_DAYS))
    return code


def join(conn, me: int, code: str) -> int:
    """Le code de l'autre, saisi : le lien est accepté des deux côtés. Un code faux, fini, le sien, ou celui d'un compte fermé ont la même réponse."""
    row = conn.execute("""SELECT i.author FROM invitations i JOIN accounts a ON a.id = i.author
                          WHERE i.code_sha256 = %s AND i.expires_at > now() AND a.closed_at IS NULL""", (digest(code),)).fetchone()
    if row is None or row["author"] == me:
        raise HTTPException(404, "ce code n'ouvre rien : demande-lui en un neuf")
    link = ask_link(conn, row["author"], me)
    accept(conn, me, link)
    conn.execute("DELETE FROM invitations WHERE author = %s", (row["author"],))
    return link


def digest(code: str) -> bytes:
    return hashlib.sha256(code.strip().lower().encode()).digest()


def people(conn, me: int) -> list[dict]:
    """Ceux à qui `me` est lié : leur nom, ce que `me` leur ouvre, ce qu'ils lui ouvrent."""
    rows = conn.execute("""SELECT l.id AS link, a.id, a.name FROM links l JOIN accounts a ON a.id = CASE WHEN l.asker = %(me)s THEN l.asked ELSE l.asker END
                           WHERE %(me)s IN (l.asker, l.asked) AND l.accepted_at IS NOT NULL AND l.cut_at IS NULL AND a.closed_at IS NULL ORDER BY a.name, a.id""", {"me": me}).fetchall()
    for row in rows:
        found = conn.execute("SELECT owner, role_key FROM openings WHERE link_id = %s ORDER BY role_key", (row["link"],)).fetchall()
        row["given"], row["theirs"] = ([one["role_key"] for one in found if (one["owner"] == me) is mine_] for mine_ in (True, False))
    return rows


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


def cut(conn, me: int, link: int) -> int:
    """Refuser, retirer ou couper. Ce que chacun avait ouvert se referme ; toute demande encore ouverte est retirée. Rend l'autre personne."""
    row = mine(conn, me, link)
    conn.execute("UPDATE links SET cut_at = now(), cut_by = %s WHERE id = %s", (me, link))
    conn.execute("DELETE FROM openings WHERE link_id = %s", (link,))
    conn.execute("UPDATE requests SET status = 'retiree', closed_at = now() WHERE link_id = %s AND closed_at IS NULL", (link,))
    return row["asked"] if row["asker"] == me else row["asker"]


def ended(conn, account: int, held: list[int]) -> dict[int, int]:
    """Parmi ces liens de ce compte, ceux qui sont coupés, et par qui ; tous, par lui, si son compte est fermé."""
    if conn.execute("SELECT 1 FROM accounts WHERE id = %s AND closed_at IS NOT NULL", (account,)).fetchone():
        return dict.fromkeys(held, account)
    return {row["id"]: row["cut_by"] for row in conn.execute("SELECT id, cut_by FROM links WHERE id = ANY(%s) AND cut_at IS NOT NULL", (held,)).fetchall()}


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


def outside(conn, me: int, role_keys: list[str]) -> list[str]:
    """Où d'autres personnes peuvent déjà lire le nom d'un de ces rôles de `me` : ouvert à l'une d'elles, ou dans un projet partagé encore ouvert."""
    people_ = conn.execute("""SELECT DISTINCT a.name FROM openings o JOIN links l ON l.id = o.link_id JOIN accounts a ON a.id = CASE WHEN l.asker = %(me)s THEN l.asked ELSE l.asker END
                              WHERE o.owner = %(me)s AND o.role_key = ANY(%(roles)s) AND l.cut_at IS NULL ORDER BY a.name""", {"me": me, "roles": role_keys}).fetchall()
    projects = conn.execute("""SELECT p.name FROM projects p WHERE p.closed_at IS NULL AND (
                                 EXISTS (SELECT 1 FROM seats s WHERE s.project_id = p.id AND s.account_id = %(me)s AND s.role_key = ANY(%(roles)s))
                                 OR EXISTS (SELECT 1 FROM project_tasks t WHERE t.project_id = p.id
                                            AND (t.carrier = %(me)s AND t.carrier_role = ANY(%(roles)s) OR t.author = %(me)s AND t.author_role = ANY(%(roles)s)))) ORDER BY p.name, p.id""",
                            {"me": me, "roles": role_keys}).fetchall()
    return [*(f"ouvert à « {row['name']} » (page « Entre vous »)" for row in people_), *(f"dans le projet partagé « {row['name']} »" for row in projects)]


def opened_to(conn, me: int, link: int) -> list[str]:
    """Les rôles de l'autre que `me` peut nommer."""
    mine(conn, me, link)
    return [row["role_key"] for row in conn.execute(
        "SELECT role_key FROM openings WHERE link_id = %s AND owner <> %s ORDER BY role_key", (link, me))]


# ---------- Les demandes ----------

def ask(conn, me: int, new: Asking) -> int:
    row = between(conn, me, new.dest)
    is_open = conn.execute("SELECT 1 FROM accounts WHERE id = %s AND closed_at IS NULL", (new.dest,)).fetchone()
    if row is None or row["accepted_at"] is None or not is_open:
        raise HTTPException(403, "aucun lien accepté avec cette personne : invite-la d'abord")
    if not is_line(new.title, TITLE_MAX):
        raise Refused(f"le titre tient en une ligne de {TITLE_MAX} caractères : mets la suite dans le détail")
    if new.text is not None:
        check_text(new.text, "détail")
    check_open(conn, me, row["id"], new.role)
    if new.by_role:
        review = conn.execute("SELECT count(*) AS n FROM requests WHERE link_id = %s AND author = %s AND status = 'a_relire'", (row["id"], me)).fetchone()["n"]
        if review >= REVIEW_MAX:
            raise HTTPException(429, f"{REVIEW_MAX} demandes attendent déjà la relecture de ta personne : elle les envoie ou les écarte d'abord")
    else:
        check_room(conn, me, row["id"])
    return conn.execute(
        """INSERT INTO requests (link_id, author, author_role, dest, dest_role, title, text, due, status, sent_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s THEN NULL ELSE now() END) RETURNING id""",
        (row["id"], me, new.by_role, new.dest, new.role and key(new.role), new.title, new.text, new.due,
         "a_relire" if new.by_role else "recue", new.by_role is not None)).fetchone()["id"]


def propose(conn, me: int, by_role: str, name: str, title: str, text: str | None, due: datetime.date | None) -> str:
    """Ce qu'une session de `me` voudrait demander à cette personne : rien ne part avant que `me` l'ait relu (release). Rend son nom."""
    found = [one for one in people(conn, me) if key(one["name"]) == key(name)]
    if len(found) != 1:
        # Sans nommer les autres : c'est la personne qui sait à qui elle est liée.
        raise Refused(f"« {name} » : {'plusieurs personnes portent ce nom' if found else 'aucune personne de ce nom n\'est liée à la tienne'}")
    ask(conn, me, Asking(found[0]["id"], title, text, None, due, by_role))
    return found[0]["name"]


def answered(conn, me: int, number: int) -> dict:
    """Ce que sa session avait proposé, et que l'autre a clos : sa réponse peut lui être rendue."""
    row = asked_by(conn, me, number, "faite", "refusee")
    if row["author_role"] is None:
        raise HTTPException(404, "aucune session n'attend cette réponse")
    return row


def check_room(conn, me: int, link: int) -> None:
    """Ce qui part vraiment, écrit par la personne ou par sa session."""
    count = conn.execute("""SELECT count(*) FILTER (WHERE status = 'recue') AS waiting, count(*) FILTER (WHERE sent_at > now() - interval '1 day') AS today
                            FROM requests WHERE link_id = %s AND author = %s""", (link, me)).fetchone()
    if count["waiting"] >= WAITING_MAX or count["today"] >= DAY_MAX:
        raise HTTPException(429, f"{WAITING_MAX} demandes en attente ou {DAY_MAX} en un jour, au plus : laisse-lui le temps d'y répondre")


def check_open(conn, me: int, link: int, role: str | None) -> None:
    # Le même refus, que le rôle existe ou non : ce qui n'est pas ouvert ne se devine pas.
    if role is not None and key(role) not in opened_to(conn, me, link):
        raise HTTPException(403, f"« {role} » ne t'est pas ouvert : adresse-toi à la personne")


def release(conn, me: int, number: int) -> None:
    """La personne laisse partir ce que sa session propose. Un rôle refermé entre-temps l'arrête."""
    row = asked_by(conn, me, number, "a_relire")
    check_open(conn, me, accepted(conn, me, row["link_id"])["id"], row["dest_role"])
    check_room(conn, me, row["link_id"])
    conn.execute("UPDATE requests SET status = 'recue', sent_at = now() WHERE id = %s", (number,))


def withdraw(conn, me: int, number: int) -> None:
    asked_by(conn, me, number, "a_relire", "recue")
    conn.execute("UPDATE requests SET status = 'retiree', closed_at = now() WHERE id = %s", (number,))


def pass_to(conn, me: int, number: int, role: str) -> dict:
    """La destinataire la passe à une de ses sessions, celle demandée ou une autre : l'intention, à valider avant d'écrire dans son espace, puis
    `handed` ou `kept`. Un geste coupé au milieu se refait."""
    row = received(conn, me, number, "recue", "transmise")
    if row["handed_at"]:
        raise HTTPException(409, "elle a changé entre-temps : recharge la page")
    conn.execute("UPDATE requests SET status = 'transmise', passed_to = %s WHERE id = %s", (key(role), number))
    return row


def handed(conn, me: int, number: int, role: str) -> None:
    conn.execute("UPDATE requests SET passed_to = %s, handed_at = now() WHERE id = %s AND dest = %s AND handed_at IS NULL", (key(role), number, me))


def kept(conn, me: int, number: int) -> None:
    """Son espace l'a refusée : elle attend toujours la personne."""
    conn.execute("UPDATE requests SET status = 'recue', passed_to = NULL WHERE id = %s AND dest = %s AND status = 'transmise' AND handed_at IS NULL", (number, me))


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
