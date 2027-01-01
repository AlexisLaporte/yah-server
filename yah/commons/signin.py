"""Se connecter à yah par le service de connexion (oidc.py). Seule entre une personne dont l'identité est déjà rattachée à un compte :
yah ne crée pas de compte au passage, et ne rapproche personne par son adresse e-mail.
Les pages sont dans host.py."""
import datetime
import hashlib
import secrets
from dataclasses import dataclass

from fastapi import HTTPException

from ..oidc import FAILED, SKEW_S, Oidc

ROUND_S = 600
# Un aller parti d'une invitation : le temps de créer son compte et d'installer une application de codes.
ARRIVING_S = 3600
LEAVING = "__Host-yah-aller"
# Par appareil, et sans prolongation : au bout, elle se connecte de nouveau, second facteur compris.
SITTING_S = 30 * 86400
# Un geste sensible (approuver une machine, ouvrir un lien, changer un réglage) demande une preuve plus récente que cela.
FRESH_S = 300


@dataclass(frozen=True)
class Sitting:
    account: int
    name: str
    is_fresh: bool


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def start(conn, oidc: Oidc, target: str, again: bool = False, entry: int | None = None) -> tuple[str, str]:
    """`entry` : l'invitation d'où elle part (entries.py). Rend (l'adresse où l'envoyer, ce que son navigateur garde pour prouver au retour que c'est lui qui est parti)."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    conn.execute("DELETE FROM signins WHERE expires_at <= now()")
    conn.execute("INSERT INTO signins (state_sha256, nonce, verifier, target, entry_id, expires_at) VALUES (%s, %s, %s, %s, %s, now() + make_interval(secs => %s))",
                 (digest(state), nonce, verifier, target, entry, ROUND_S if entry is None else ARRIVING_S))
    return oidc.link(state, nonce, verifier, again, is_new=entry is not None), state


def take(conn, state: str, kept: str) -> dict:
    """La connexion commencée, une seule fois ; à valider avant d'appeler le service. `kept` : ce qu'a gardé le navigateur."""
    if not state or not secrets.compare_digest(state.encode(), kept.encode()):
        raise HTTPException(401, FAILED)
    row = conn.execute("DELETE FROM signins WHERE state_sha256 = %s AND expires_at > now() RETURNING nonce, verifier, target, entry_id, "
                       "extract(epoch FROM expires_at)::float8 - CASE WHEN entry_id IS NULL THEN %s ELSE %s END AS started", (digest(state), ROUND_S, ARRIVING_S)).fetchone()
    if row is None:
        raise HTTPException(401, FAILED)
    return row


def open_sitting(conn, issuer: str, sub: str, at: int, started: float, again: int | None = None) -> str:
    """Rend le cookie, dont yah ne garde que l'empreinte. La preuve (`at`) date de cet aller (`started`), pas d'une connexion restée ouverte ailleurs. `again` : le compte déjà connecté qui prouve de nouveau qui il est ; un autre est refusé."""
    if at < started - SKEW_S:
        raise HTTPException(401, FAILED)
    row = conn.execute("""SELECT a.id FROM identities i JOIN accounts a ON a.id = i.account_id
                          WHERE i.issuer = %s AND i.sub = %s AND a.closed_at IS NULL""", (issuer, sub)).fetchone()
    if row is None:
        raise HTTPException(403, "ce compte n'est pas invité dans yah")
    if again is not None and row["id"] != again:
        raise HTTPException(403, "ce n'est pas le compte connecté")
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sittings WHERE expires_at <= now()")
    conn.execute("INSERT INTO sittings (token_sha256, account_id, authenticated_at, expires_at) VALUES (%s, %s, %s, now() + make_interval(secs => %s))",
                 (digest(token), row["id"], datetime.datetime.fromtimestamp(at, datetime.UTC), SITTING_S))
    return token


def sitting(conn, token: str) -> Sitting | None:
    row = conn.execute("""SELECT a.id, a.name, s.authenticated_at > now() - make_interval(secs => %s) AS is_fresh
                          FROM sittings s JOIN accounts a ON a.id = s.account_id
                          WHERE s.token_sha256 = %s AND s.expires_at > now() AND a.closed_at IS NULL""", (FRESH_S, digest(token))).fetchone()
    return row and Sitting(row["id"], row["name"], row["is_fresh"])


def leave(conn, token: str) -> None:
    conn.execute("DELETE FROM sittings WHERE token_sha256 = %s", (digest(token),))


def leave_everywhere(conn, account: int) -> None:
    conn.execute("DELETE FROM sittings WHERE account_id = %s", (account,))
