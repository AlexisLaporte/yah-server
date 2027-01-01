"""L'invitation d'une personne dans un groupe, par un lien : ce qu'en garde le commun. Les pages et l'entrée dans l'espace : entry_page.py.

1. Le lien sert une fois, pour une adresse et un groupe, trois jours au plus. Une nouvelle invitation à la même adresse dans ce groupe remplace la première.
2. Il ne suffit pas : la personne prouve cette adresse et un second facteur auprès du service de connexion, dans l'aller parti de ce lien.
3. Fini, annulé, déjà servi, ouvert par une autre adresse : la même réponse, partout.
4. L'adresse s'efface dès que l'invitation ne vaut plus.
"""
import datetime
import hashlib
import secrets

from fastapi import HTTPException

from . import links

DAYS, LIVE_MAX = 3, 10
# Entre la connexion et le bouton « Entrer ».
ARRIVAL_S = 1800
REFUSED = "ce lien ne fonctionne pas"
LIVE = """e.cancelled_at IS NULL AND e.entered_at IS NULL AND e.expires_at > now()
          AND EXISTS (SELECT 1 FROM accounts a WHERE a.id = e.author AND a.closed_at IS NULL)"""


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def same(address: str) -> str:
    return address.strip().lower()


def refuse() -> HTTPException:
    return HTTPException(403, REFUSED)


def invite(conn, me: int, group: str, address: str) -> tuple[str, datetime.datetime]:
    """(le secret du lien, sa fin)."""
    address = same(address)
    conn.execute(f"UPDATE entries e SET cancelled_at = now() WHERE author = %s AND group_name = %s AND address = %s AND used_by IS NULL AND {LIVE}", (me, group, address))
    if conn.execute(f"SELECT count(*) AS n FROM entries e WHERE author = %s AND {LIVE}", (me,)).fetchone()["n"] >= LIVE_MAX:
        raise HTTPException(429, f"{LIVE_MAX} invitations attendent déjà : annules-en une d'abord")
    secret = secrets.token_urlsafe(32)
    row = conn.execute("""INSERT INTO entries (author, group_name, address, secret_sha256, expires_at)
                          VALUES (%s, %s, %s, %s, now() + make_interval(days => %s)) RETURNING expires_at""", (me, group, address, digest(secret), DAYS)).fetchone()
    forget(conn)
    return secret, row["expires_at"]


def waiting(conn, me: int, group: str | None = None) -> list[dict]:
    """Ses invitations en cours : dans ce groupe, ou dans tous."""
    return conn.execute(f"""SELECT e.id, e.group_name, e.address, e.expires_at FROM entries e
                            WHERE author = %s AND (%s::text IS NULL OR group_name = %s) AND {LIVE} ORDER BY e.id""", (me, group, group)).fetchall()


def devices(conn, me: int, group: str) -> dict[int, str]:
    """L'appareil de chaque compte entré par un lien, d'après son navigateur."""
    return {row["used_by"]: row["device"] for row in conn.execute(
        "SELECT used_by, device FROM entries WHERE author = %s AND group_name = %s AND entered_at IS NOT NULL ORDER BY id", (me, group)).fetchall()}


def cancel(conn, me: int, number: int) -> dict:
    """Une entrée commencée et pas finie se défait aussi (entry_page.py)."""
    row = conn.execute("""UPDATE entries SET cancelled_at = now() WHERE id = %s AND author = %s AND cancelled_at IS NULL AND entered_at IS NULL
                          RETURNING group_name, used_by""", (number, me)).fetchone()
    if row is None:
        raise HTTPException(409, "cette invitation n'attend plus : recharge la page")
    forget(conn)
    return row


def made_links(conn) -> list[dict]:
    """Les liens entre deux comptes nés d'une invitation, et encore là : sans aucun groupe, ils n'ont plus de raison d'être (entry_page.loosen)."""
    return conn.execute("""SELECT DISTINCT e.author, e.used_by AS account FROM entries e JOIN links l ON l.id = e.link_made WHERE l.cut_at IS NULL""").fetchall()


def made_link(conn, me: int, account: int) -> int | None:
    """Le lien né d'une invitation, sauf si ce compte est en train d'entrer. Un lien qui existait avant n'en est pas un."""
    row = conn.execute(f"""SELECT l.id FROM entries m JOIN links l ON l.id = m.link_made WHERE m.author = %(me)s AND m.used_by = %(account)s AND l.cut_at IS NULL
                           AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.author = %(me)s AND e.used_by = %(account)s AND {LIVE})""", {"me": me, "account": account}).fetchone()
    return row and row["id"]


def forget(conn) -> None:
    conn.execute(f"UPDATE entries e SET address = NULL, issuer = NULL, sub = NULL, arrival_sha256 = NULL WHERE address IS NOT NULL AND NOT ({LIVE})")


# ---------- Côté de la personne invitée ----------

def by(conn, column: str, value: object, more: str = "") -> dict:
    """L'invitation, si elle vaut encore. `column` et `more` viennent de ce module."""
    row = conn.execute(f"SELECT e.*, a.name AS inviter FROM entries e JOIN accounts a ON a.id = e.author WHERE e.{column} = %s AND {LIVE} {more}", (value,)).fetchone()
    if row is None:
        raise refuse()
    return row


def by_secret(conn, secret: str) -> dict:
    return by(conn, "secret_sha256", digest(secret))


def by_arrival(conn, token: str) -> dict:
    return by(conn, "arrival_sha256", digest(token), f"AND e.arrived_at > now() - interval '{ARRIVAL_S} seconds'")


def arrive(conn, number: int, issuer: str, sub: str, at: int, address: str | None) -> str:
    """Elle a prouvé qui elle est : ce que son navigateur garde jusqu'au bouton. Rien n'est encore ouvert, ni créé."""
    row = by(conn, "id", number)
    account = account_of(conn, issuer, sub)
    if address is None or same(address) != row["address"] or account and (account["closed_at"] or account["id"] == row["author"]) \
            or row["used_by"] not in (None, account and account["id"]):
        raise refuse()
    token = secrets.token_urlsafe(32)
    done = conn.execute(f"UPDATE entries e SET issuer = %s, sub = %s, arrival_sha256 = %s, arrived_at = to_timestamp(%s) WHERE id = %s AND {LIVE}",
                        (issuer, sub, digest(token), at, number))
    if not done.rowcount:
        raise refuse()
    return token


def account_of(conn, issuer: str, sub: str) -> dict | None:
    return conn.execute("SELECT a.* FROM identities i JOIN accounts a ON a.id = i.account_id WHERE i.issuer = %s AND i.sub = %s", (issuer, sub)).fetchone()


def take(conn, token: str, name: str) -> dict:
    """Le premier temps, sous le verrou du commun : son compte, le lien entre les deux, et l'invitation prise. Le même compte peut le refaire ; aucun autre."""
    row = by_arrival(conn, token)
    account = account_of(conn, row["issuer"], row["sub"])
    if account is None:
        account = conn.execute("INSERT INTO accounts (name) VALUES (%s) RETURNING *", (name,)).fetchone()
        conn.execute("INSERT INTO identities (issuer, sub, account_id) VALUES (%s, %s, %s)", (row["issuer"], row["sub"], account["id"]))
    if account["closed_at"] or account["id"] == row["author"]:
        raise refuse()
    there, made = links.between(conn, row["author"], account["id"]), None
    if there is None:
        there = conn.execute("INSERT INTO links (asker, asked) VALUES (%s, %s) RETURNING *", (row["author"], account["id"])).fetchone()
        made = there["id"]
    if there["accepted_at"] is None:
        conn.execute("UPDATE links SET accepted_at = now() WHERE id = %s", (there["id"],))
    taken = conn.execute(f"""UPDATE entries e SET used_by = %s, link_made = coalesce(link_made, %s)
                             WHERE id = %s AND (used_by IS NULL OR used_by = %s) AND {LIVE}""", (account["id"], made, row["id"], account["id"]))
    if not taken.rowcount:
        raise refuse()
    return {**row, "account": account["id"], "link": there["id"]}


def finish(conn, number: int, account: int, device: str) -> bool:
    """Le second temps, une fois dans le groupe. Faux si l'invitation a été annulée entre-temps : l'entrée se défait."""
    conn.execute("""UPDATE entries SET entered_at = now(), device = %s, address = NULL, issuer = NULL, sub = NULL, arrival_sha256 = NULL
                           WHERE id = %s AND used_by = %s AND cancelled_at IS NULL AND entered_at IS NULL""", (device, number, account))
    # Déjà finie par un essai simultané du même compte : elle est bien entrée.
    return conn.execute("SELECT 1 FROM entries WHERE id = %s AND used_by = %s AND cancelled_at IS NULL", (number, account)).fetchone() is not None
