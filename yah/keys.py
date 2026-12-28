"""Les clés des machines : chacune garde la sienne, et en tire des jetons d'une heure.
La page où la personne approuve et révoque reste à faire : d'ici là, une clé présentée n'ouvre rien, et le jeton de machine sert.

1. La machine présente sa clé publique et un nom, et reçoit un code (`enrol`). La clé n'ouvre encore rien.
2. La personne tape ce code sur le site (`approve`) : l'accord porte sur cette clé exacte. Une machine n'approuve ni ne révoque rien.
3. La machine signe une demande d'une minute, qui ne sert qu'une fois, et reçoit un jeton (`issue`). Le précédent finit peu après.
4. yah retient les réseaux d'où le jeton sert (`noted`), et prévient. La personne révoque d'un geste (`revoke`).

yah ne distingue pas les programmes d'une même machine : qui y lit le jeton en cours s'en sert jusqu'à sa fin.
"""
import base64
import hashlib
import re
import secrets
from dataclasses import dataclass

import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import HTTPException

from . import settings
from .locks import lock
from .reservations import BROWSER
from .rules import MACHINE, Refused
from .space import here

CODE_S, CODE_LETTERS, CODE_SIZE = 600, "23456789ABCDEFGHJKMNPQRSTVWXYZ", 10
# Les inscriptions en attente à la fois : en tout, et d'une même adresse.
WAITING, WAITING_HERE = 50, 5
TOKEN_S, ASSERTION_S, SKEW_S = 3600, 60, 10
# Un jeton neuf laisse ce délai au précédent, le temps que tous les programmes de la machine le relisent.
RETIRE_S = 240
SILENT_DAYS = 30
FINGERPRINT, ONCE = re.compile(r"[0-9a-f]{64}"), re.compile(r"[A-Za-z0-9_-]{16,64}")
CLAIMS = ["iss", "aud", "iat", "exp", "jti"]
UNKNOWN = "clé inconnue, en attente d'approbation, ou révoquée"


@dataclass(frozen=True)
class Enrolled:
    code: str
    fingerprint: str
    expires_in: int = CODE_S


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def fingerprint(public_key: bytes) -> str:
    """Ce que la machine et la page montrent toutes deux, et par quoi la machine se nomme."""
    return hashlib.sha256(public_key).hexdigest()


def audience() -> str:
    """À qui s'adresse une demande de jeton : ce service, et cet espace."""
    return f"{settings.origin()}/machines/token#{here().name}"


def parse_key(value: str) -> bytes:
    try:
        raw = base64.b64decode(value, validate=True)
        Ed25519PublicKey.from_public_bytes(raw)
    except (ValueError, UnsupportedAlgorithm):
        raise Refused("clé publique Ed25519 attendue, en base64") from None
    return raw


# ---------- L'inscription ----------

def enrol(conn, name: str, public_key: bytes, address: str) -> Enrolled:
    if not MACHINE.fullmatch(name) or name == BROWSER:
        raise Refused("nom de machine attendu : lettres, chiffres, « ._- »")
    lock(conn, "machines")
    conn.execute("DELETE FROM machine_enrolments WHERE expires_at <= now()")
    if conn.execute("SELECT 1 FROM machine_keys WHERE public_key = %s", (public_key,)).fetchone():
        raise HTTPException(409, "cette clé est déjà inscrite, ou l'a été : en créer une autre")
    waiting = conn.execute("SELECT count(*) AS total, count(*) FILTER (WHERE address = %s) AS here FROM machine_enrolments", (address,)).fetchone()
    if waiting["total"] >= WAITING or waiting["here"] >= WAITING_HERE:
        raise HTTPException(429, "trop d'inscriptions en attente : réessayer dans dix minutes")
    code = "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_SIZE))
    conn.execute("""INSERT INTO machine_enrolments (machine, public_key, code_sha256, address, expires_at)
                    VALUES (%s, %s, %s, %s, now() + make_interval(secs => %s))""", (name, public_key, digest(code), address, CODE_S))
    return Enrolled(code, fingerprint(public_key))


def waiting_for(conn, code: str) -> dict:
    """L'inscription que ce code désigne, à montrer avant l'accord : nom, empreinte, heure, réseau, et si ce nom sert déjà."""
    typed = "".join(code.upper().split()).replace("-", "")
    row = conn.execute("""SELECT e.*, EXISTS (SELECT 1 FROM machines m WHERE m.name = e.machine) AS is_known,
                                 EXISTS (SELECT 1 FROM machines m WHERE m.name = e.machine AND (m.revoked_at IS NOT NULL OR m.role_key IS NOT NULL)) AS is_closed
                          FROM machine_enrolments e WHERE code_sha256 = %s AND expires_at > now()""", (digest(typed),)).fetchone()
    if row is None:
        raise HTTPException(404, "code inconnu, périmé ou déjà servi")
    return {**row, "fingerprint": fingerprint(row["public_key"])}


def approve(conn, person: str, code: str, seen: str, replaces: bool) -> str:
    """`seen` : l'empreinte que la page a montrée ; `replaces` : la personne sait que ce nom sert déjà, et le donne à cette clé.
    Le jeton durable de cette machine, s'il en restait un, ne vaut plus rien. À l'appelant de vider les jetons gardés en mémoire (auth.py)."""
    lock(conn, "machines")
    row = waiting_for(conn, code)
    if row["fingerprint"] != seen:
        raise HTTPException(409, "cette clé n'est pas celle que la page a montrée")
    name = row["machine"]
    if row["is_closed"]:
        raise HTTPException(409, f"« {name} » est un agent, ou a été retirée : choisir un autre nom")
    if row["is_known"] and not replaces:
        raise HTTPException(409, f"« {name} » existe déjà : confirmer que cette clé la remplace")
    if not row["is_known"]:
        conn.execute("INSERT INTO machines (name) VALUES (%s)", (name,))
    revoke(conn, name)
    conn.execute("INSERT INTO machine_keys (machine, public_key, approved_by) VALUES (%s, %s, %s)", (name, row["public_key"], person))
    conn.execute("DELETE FROM machine_enrolments WHERE id = %s", (row["id"],))
    return name


def revoke(conn, name: str) -> bool:
    """La clé et ses jetons ne valent plus rien. À l'appelant de vider ensuite les jetons gardés en mémoire (auth.py)."""
    row = conn.execute("UPDATE machine_keys SET revoked_at = now() WHERE machine = %s AND revoked_at IS NULL RETURNING id", (name,)).fetchone()
    if row:
        conn.execute("DELETE FROM machine_tokens WHERE key_id = %s", (row["id"],))
    return row is not None


def pin(conn, name: str, networks: list[str]) -> None:
    """Elle ne parle plus que de ces réseaux ; une liste vide la laisse parler de partout."""
    if not conn.execute("UPDATE machine_keys SET pinned = %s WHERE machine = %s AND revoked_at IS NULL", (networks, name)).rowcount:
        raise HTTPException(404, f"aucune clé en service pour « {name} »")


# ---------- Le jeton ----------

def issue(conn, assertion: str, network: str) -> str | None:
    """Échange une demande signée contre un jeton de TOKEN_S secondes. Tout refus d'identité a la même réponse. Rien si la machine n'a pas
    le droit de parler de ce réseau : à l'appelant de le dire une fois la transaction validée, pour que l'alerte reste."""
    key = signer(conn, assertion)
    claims = verified(assertion, key["public_key"])
    conn.execute("DELETE FROM machine_assertions WHERE expires_at <= now()")
    if not conn.execute("""INSERT INTO machine_assertions (key_id, jti, expires_at) VALUES (%s, %s, to_timestamp(%s) + make_interval(secs => %s))
                           ON CONFLICT DO NOTHING""", (key["id"], claims["jti"], claims["exp"], SKEW_S)).rowcount:
        raise HTTPException(401, "demande déjà servie")
    if key["is_silent"]:
        raise HTTPException(403, f"machine muette depuis {SILENT_DAYS} jours : l'inscrire de nouveau")
    if not noted(conn, key, network):
        return None
    token = "yah_" + secrets.token_urlsafe(32)
    conn.execute("DELETE FROM machine_tokens WHERE expires_at <= now()")
    conn.execute("UPDATE machine_tokens SET expires_at = least(expires_at, now() + make_interval(secs => %s)) WHERE key_id = %s", (RETIRE_S, key["id"]))
    conn.execute("INSERT INTO machine_tokens (token_sha256, key_id, expires_at) VALUES (%s, %s, now() + make_interval(secs => %s))",
                 (digest(token), key["id"], TOKEN_S))
    conn.execute("UPDATE machine_keys SET last_at = now() WHERE id = %s", (key["id"],))
    return token


def signer(conn, assertion: str) -> dict:
    """La clé dont la demande se réclame, verrouillée ; sa signature reste à vérifier."""
    try:
        claimed = jwt.decode(assertion, options={"verify_signature": False}).get("iss")
    except jwt.PyJWTError:
        raise HTTPException(401, "demande signée attendue") from None
    if not isinstance(claimed, str) or not FINGERPRINT.fullmatch(claimed):
        raise HTTPException(401, UNKNOWN)
    row = conn.execute("""SELECT k.*, k.last_at < now() - make_interval(days => %s) AS is_silent FROM machine_keys k JOIN machines m ON m.name = k.machine
                          WHERE encode(sha256(k.public_key), 'hex') = %s AND k.revoked_at IS NULL AND m.revoked_at IS NULL FOR UPDATE OF k""",
                       (SILENT_DAYS, claimed)).fetchone()
    if row is None:
        raise HTTPException(401, UNKNOWN)
    return row


def verified(assertion: str, public_key: bytes) -> dict:
    try:
        claims = jwt.decode(assertion, Ed25519PublicKey.from_public_bytes(public_key), algorithms=["EdDSA"], audience=audience(),
                            leeway=SKEW_S, options={"require": CLAIMS, "strict_aud": True})
    except jwt.PyJWTError:
        raise HTTPException(401, UNKNOWN) from None
    if not isinstance(claims["jti"], str) or not ONCE.fullmatch(claims["jti"]) or not 0 < claims["exp"] - claims["iat"] <= ASSERTION_S:
        raise HTTPException(401, UNKNOWN)
    return claims


def holder(conn, token_sha256: bytes) -> dict | None:
    """À qui est ce jeton, et combien de secondes il lui reste."""
    return conn.execute("""SELECT k.id, k.machine, k.pinned, extract(epoch FROM t.expires_at - now())::float8 AS seconds
                           FROM machine_tokens t JOIN machine_keys k ON k.id = t.key_id JOIN machines m ON m.name = k.machine
                           WHERE t.token_sha256 = %s AND t.expires_at > now() AND k.revoked_at IS NULL AND m.revoked_at IS NULL""",
                        (token_sha256,)).fetchone()


# ---------- Les réseaux ----------

def noted(conn, key: dict, network: str) -> bool:
    """Retient d'où parle cette clé, et prévient de ce qui surprend. Rend si elle a le droit de parler de là."""
    if key["pinned"] and network not in key["pinned"]:
        warn(conn, key["id"], "refuse", network)
        return False
    is_new = conn.execute("""INSERT INTO machine_networks (key_id, network) VALUES (%s, %s) ON CONFLICT (key_id, network) DO UPDATE
                             SET last_at = now() RETURNING xmax = 0 AS is_new""", (key["id"], network)).fetchone()["is_new"]
    others = conn.execute("SELECT count(*) AS n, count(*) FILTER (WHERE last_at > now() - interval '1 hour') AS recent FROM machine_networks "
                          "WHERE key_id = %s AND network <> %s", (key["id"], network)).fetchone()
    # Deux nouvelles à part : une machine qui alterne entre deux réseaux ne cache pas l'arrivée d'un troisième.
    if is_new and others["n"]:
        warn(conn, key["id"], "reseau", network)
    if others["recent"]:
        warn(conn, key["id"], "ensemble", network)
    return True


def warn(conn, key_id: int, kind: str, network: str) -> None:
    """Une fois par heure, par sorte et par réseau : répétée à chaque appel, elle ne serait plus lue."""
    conn.execute("""INSERT INTO machine_alerts (key_id, kind, network) SELECT %(key)s, %(kind)s, %(network)s WHERE NOT EXISTS (
                    SELECT 1 FROM machine_alerts WHERE key_id = %(key)s AND kind = %(kind)s AND network = %(network)s AND at > now() - interval '1 hour')""",
                 {"key": key_id, "kind": kind, "network": network})
