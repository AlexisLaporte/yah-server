"""Qui parle : la machine vient du jeton, le rôle et la session des en-têtes.

Un jeton vaut pour une machine, ou pour un agent : celui-là ne tient qu'un rôle et n'ouvre que /mcp (agent_of). Le rôle et la session sont déclarés par
le mod de cette machine : ce n'est pas une frontière contre une session malveillante
de la même machine, mais un auteur connu à chaque écriture.
"""
import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass
from urllib.parse import unquote

from psycopg.types.json import Jsonb
from fastapi import Depends, Header, HTTPException, Request

from . import keys, reservations
from .limits import network
from .names import Names
from .rules import PERSON, SID, is_short, key


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def new_token() -> str:
    return "yah_" + secrets.token_urlsafe(32)


@dataclass(frozen=True)
class Author:
    machine: str
    role: str | None
    # Une session, ou (jamais les deux) une surface sans session : le centre des sessions d'une machine.
    session: str | None
    surface: str | None = None


# La surface admise sans session ni rôle (Yah-Surface), et pour les seuls acteurs (editor_of).
CENTRE = "centre"


# Un jeton reconnu est gardé en mémoire TOKEN_TTL_S secondes : une interrogation toutes
# les 30 s ne coûte pas une requête ; une révocation prend effet dans ce délai.
TOKEN_TTL_S = 60.0


def admitted(request: Request) -> None:
    """La requête a passé l'entrée de cette installation (entry.py), sinon 401."""
    request.app.state.entry.admit(request)


def served(request: Request) -> None:
    """Un fichier du site : à une personne connectée ou à une machine admise, il ne porte rien de personne."""
    request.app.state.entry.serve(request)


def address_of(request: Request) -> str:
    """Le réseau d'où vient la requête, celui que dit le relais de confiance (FORWARDED_ALLOW_IPS, lu par uvicorn)."""
    return network(request.client.host if request.client else "")


@dataclass(frozen=True)
class Held:
    """Un jeton reconnu. `until` : d'ici là, il se passe de la base ; `address`, d'où il l'a fait (vide : peu importe)."""
    name: str
    role_key: str | None
    until: float
    address: str | None


def bearer_of(request: Request, authorization: str = Header(default=""), passed: None = Depends(admitted)) -> tuple[str, str | None]:
    """Le nom que porte le jeton, et la clé du seul rôle qu'il tient si c'est celui d'un agent."""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "jeton attendu : Authorization: Bearer <jeton>")
    found = held(request.app, token, address_of(request))
    return found.name, found.role_key


def held(app, token: str, address: str) -> Held:
    """Le jeton d'une machine ou d'un agent, présenté depuis ce réseau ; 401 ou 403 sinon."""
    digest = token_digest(token)
    known: dict[bytes, Held] = app.state.tokens
    found = known.get(digest)
    if found is None or time.monotonic() >= found.until or found.address not in (None, address):
        # Un jeton fini n'est plus présenté : sans ce ménage, il resterait en mémoire.
        for one, old in list(known.items()):
            if time.monotonic() >= old.until:
                known.pop(one, None)
        found = recognized(app, digest, address)
        known[digest] = found
    return found


def recognized(app, digest: bytes, address: str) -> Held:
    now = time.monotonic()
    with app.state.pool.connection() as conn:
        # Une machine dont une clé a été approuvée, même révoquée depuis, n'entre plus par son jeton durable.
        row = conn.execute("""SELECT name, role_key FROM machines m WHERE token_sha256 = %s AND revoked_at IS NULL
                              AND NOT EXISTS (SELECT 1 FROM machine_keys k WHERE k.machine = m.name)""", (digest,)).fetchone()
        if row is not None and app.state.entry.takes_durable:
            return Held(row["name"], row["role_key"], now + TOKEN_TTL_S, None)
        # Un jeton court (keys.py) finit à l'heure dite, et ne sert que d'où sa machine a le droit de parler.
        key = keys.holder(conn, digest)
        is_allowed = key is not None and keys.noted(conn, key, address)
    if key is None:
        app.state.tokens.pop(digest, None)
        raise HTTPException(401, "jeton inconnu ou révoqué")
    if not is_allowed:
        raise HTTPException(403, f"« {key['machine']} » n'a pas le droit de parler de ce réseau")
    return Held(key["machine"], None, now + min(TOKEN_TTL_S, key["seconds"]), address)


def machine_of(bearer: tuple[str, str | None] = Depends(bearer_of)) -> str:
    name, role_key = bearer
    if role_key is not None:
        raise HTTPException(403, f"« {name} » est un agent : son jeton n'ouvre que /mcp")
    return name


def agent_of(request: Request, bearer: tuple[str, str | None] = Depends(bearer_of)) -> Author:
    """Un agent parle au nom du rôle de son jeton, et de lui seul. Son client ne dit pas quelle conversation appelle :
    toutes ont le même identifiant."""
    name, role_key = bearer
    if role_key is None:
        raise HTTPException(403, f"« {name} » est une machine : /mcp n'ouvre qu'au jeton d'un agent (yah agent add)")
    with request.app.state.pool.connection() as conn:
        role = conn.execute("SELECT name FROM actors WHERE name_key = %s", (role_key,)).fetchone()["name"]
        reservations.check_role(conn, role, name)
    return Author(machine=name, role=role, session=str(uuid.uuid5(uuid.NAMESPACE_URL, f"yah://agent/{name}")))


def author_of(
    request: Request,
    machine: str = Depends(machine_of),
    yah_role: str | None = Header(default=None),
    yah_session: str | None = Header(default=None),
    yah_surface: str | None = Header(default=None),
) -> Author:
    if yah_surface is not None:
        raise HTTPException(403, "Yah-Surface n'écrit que les acteurs : PUT /actors/{rôle}")
    if yah_session is None:
        raise HTTPException(400, "en-tête Yah-Session attendu : l'identifiant complet de la session qui écrit")
    return checked_author(request, machine, yah_role, yah_session)


def editor_of(
    request: Request,
    machine: str = Depends(machine_of),
    yah_role: str | None = Header(default=None),
    yah_session: str | None = Header(default=None),
    yah_surface: str | None = Header(default=None),
) -> Author:
    """Qui change un acteur : une session sous son rôle, ou le centre des sessions d'une machine. Le
    centre signe de sa surface et non du nom de la personne : toute session de la machine peut lire son
    jeton, il n'atteste donc pas que la personne a agi."""
    if yah_surface is None:
        author = author_of(request, machine, yah_role, yah_session, None)
        if author.role is None:
            raise HTTPException(400, "en-tête Yah-Role attendu : on sait toujours quel rôle a changé l'organigramme")
        return author
    if yah_surface != CENTRE or yah_role is not None or yah_session is not None:
        raise HTTPException(400, f"Yah-Surface : « {CENTRE} » seulement, sans Yah-Role ni Yah-Session")
    return Author(machine=machine, role=None, session=None, surface=yah_surface)


def checked_author(request: Request, machine: str, yah_role: str | None, yah_session: str) -> Author:
    """Le rôle et la session qu'une machine déclare, vérifiés : un rôle réservé à une autre machine,
    la personne, ou une session publiée par une autre machine sont refusés."""
    if not SID.fullmatch(yah_session):
        raise HTTPException(400, "en-tête Yah-Session attendu : l'identifiant complet de la session qui écrit")
    role = None if yah_role is None else role_from_header(yah_role)
    if role is not None and key(role) == PERSON:
        raise HTTPException(403, f"« {PERSON} » n'est pas un rôle : c'est la personne, qui répond par /boite ou le bandeau")
    with request.app.state.pool.connection() as conn:
        if role is not None:
            # Une session peut encore signer d'un ancien nom de son rôle.
            role = Names(conn).current(role)
            reservations.check_role(conn, role, machine)
        # Les identifiants de session sont publics (GET /sessions) : celui qu'une autre machine
        # publie n'est pas une session de celle-ci.
        if conn.execute(
                "SELECT 1 FROM session_snapshots WHERE machine <> %s AND sessions @> %s",
                (machine, Jsonb([{"sid": yah_session}]))).fetchone():
            raise HTTPException(403, "Yah-Session : cette session est publiée par une autre machine")
    return Author(machine=machine, role=role, session=yah_session)


def role_from_header(value: str) -> str:
    """Yah-Role encodé en pourcent, UTF-8 (« atelier%20donn%C3%A9es ») : un en-tête ne porte que de
    l'ASCII. Une forme courte ne contient jamais « % » : le décodage n'est jamais ambigu."""
    try:
        role = unquote(value, errors="strict")
    except UnicodeDecodeError:
        role = None
    if role is None or not is_short(role):
        raise HTTPException(400, "en-tête Yah-Role : le rôle encodé en pourcent (UTF-8), 80 caractères au plus, "
                                 "lettres, chiffres, espace et « _.@- »")
    return role
