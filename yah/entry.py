"""L'entrée : ce qui garde yah devant le jeton de machine, et qui reconnaît la personne dans son navigateur.

Deux entrées, au choix de l'installation ; une seule est réglée, sinon yah ne démarre pas :

- Cloudflare Access (access.py) : chaque requête, d'une machine ou d'une personne, porte son assertion
  signée ; la personne est reconnue à son adresse e-mail.
    YAH_ACCESS_ISSUER, YAH_ACCESS_AUDIENCE
    YAH_PEOPLE             « adresse=Nom », séparées par des virgules : la personne à qui les sessions appartiennent
    YAH_MEMBERS            de même, facultatif : les membres, qui n'ouvrent que la page « À faire » (todos.py)
- Un mot de passe : la personne se connecte sur /entrer. Le jeton de machine est alors la seule garde des
  machines : yah doit être servi en https.
    YAH_PASSWORD_HASH      rendu par « yah password » ; le changer ferme toutes les connexions
    YAH_PERSON             son nom, qui signe ce qu'elle écrit
"""
import base64
import hashlib
import hmac
import os
import secrets
import threading
import urllib.parse
from dataclasses import dataclass

import jwt
from fastapi import HTTPException, Request

from . import settings
from .access import Access
from .limits import Tries
from .rules import PERSON, key

ASSERTION = "cf-access-jwt-assertion"
SESSION_S = 7 * 24 * 3600
# Les essais de mot de passe : TRIES par TRIES_S secondes et par adresse, celle que dit le relais de confiance
# (FORWARDED_ALLOW_IPS, lu par uvicorn), et AROUND par bloc IPv6 plus large ; AT_ONCE calculs à la fois, chacun coûtant
# 32 Mo exprès : un essai de plus attend WAIT_S, pas davantage, pour ne pas occuper le service.
TRIES, AROUND, TRIES_S = 10, 30, 60.0
AT_ONCE, WAIT_S = 2, 0.5
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


@dataclass(frozen=True)
class Known:
    """Une personne reconnue : son nom, l'identifiant de sa connexion, et sa clé (PERSON, ou celle d'un membre)."""
    name: str
    sub: str
    key: str = PERSON
    # Elle a prouvé qui elle est il y a peu. Là où les connexions n'ont pas d'âge, il n'y a pas non plus d'autre personne à qui montrer quoi que ce soit.
    is_fresh: bool = True


class ByAccess:
    # Un jeton durable de machine y entre (auth.py).
    takes_durable = True

    def __init__(self, access: Access, owners: dict[str, str], members: dict[str, str] | None = None):
        self.access, self.owners, self.members = access, owners, members or {}
        keys = [key(name) for name in self.members.values()]
        if PERSON in keys or "session" in keys or len({*keys, *map(key, owners.values())}) != len(keys) + len(set(map(key, owners.values()))) \
                or self.members.keys() & owners.keys():
            raise RuntimeError("YAH_MEMBERS : une adresse et un nom à soi par membre, absents de YAH_PEOPLE")

    def _claims(self, request: Request) -> dict:
        assertion = request.headers.get(ASSERTION)
        if not assertion:
            raise HTTPException(401, f"assertion Cloudflare Access absente : passer par {settings.origin()}")
        try:
            return self.access.verify(assertion)
        except (jwt.PyJWTError, jwt.PyJWKClientError) as error:
            raise HTTPException(401, f"assertion Cloudflare Access refusée : {error}")

    def admit(self, request: Request) -> None:
        self._claims(request)

    # Un fichier du site (auth.served) passe la même entrée.
    serve = admit

    def still(self, request: Request) -> bool:
        """Une connexion déjà ouverte vaut-elle encore, à part son jeton ?"""
        return True

    def person(self, request: Request) -> Known:
        """Celle à qui les sessions appartiennent : un membre est refusé."""
        found = self.anyone(request)
        if found.key != PERSON:
            raise HTTPException(403, "cette page n'est pas ouverte aux membres : la tienne est /a-faire")
        return found

    def anyone(self, request: Request) -> Known:
        """Elle, ou un membre : pour les seules routes de todos.py."""
        claims = self._claims(request)
        email, sub = str(claims.get("email", "")).lower(), str(claims.get("sub") or "inconnu")
        if email in self.owners:
            return Known(self.owners[email], sub)
        if email in self.members:
            return Known(self.members[email], sub, key(self.members[email]))
        raise HTTPException(403, "cette page n'est ouverte qu'aux personnes déclarées dans YAH_PEOPLE")

    def people(self) -> dict[str, str]:
        """Clé → nom, de tous ceux qui entrent."""
        return {**{PERSON: name for name in self.owners.values()}, **{key(name): name for name in self.members.values()}}


class ByPassword:
    takes_durable = True

    def __init__(self, name: str, password_hash: str):
        self.name = name
        self.salt, self.digest = parse_hash(password_hash)
        # Chaque connexion garde cette clé, tirée de l'empreinte : changer le mot de passe les ferme toutes.
        self.key = hmac.digest(self.digest, b"yah: connexions", "sha256")
        self.secure = settings.origin().startswith("https://")
        self.cookie = "__Host-yah" if self.secure else "yah"
        self.tries = Tries(TRIES, AROUND, TRIES_S)
        self.slots = threading.BoundedSemaphore(AT_ONCE)

    def admit(self, request: Request) -> None:
        """Rien devant le jeton de machine."""

    serve = admit

    def still(self, request: Request) -> bool:
        return True

    def person(self, request: Request) -> Known:
        token = request.cookies.get(self.cookie)
        if token:
            with request.app.state.pool.connection() as conn:
                if conn.execute("SELECT 1 FROM logins WHERE token_sha256 = %s AND password_key = %s AND expires_at > now()",
                                (_sha256(token), self.key)).fetchone():
                    return Known(self.name, "mot de passe")
        if request.method != "GET":
            raise HTTPException(401, "connexion expirée : revenir sur la page et se reconnecter")
        query = f"?{request.url.query}" if request.url.query else ""
        raise HTTPException(303, "connexion requise", headers={"Location": login_link(request.url.path + query)})

    def anyone(self, request: Request) -> Known:
        """Un mot de passe : une seule personne, aucun membre."""
        return self.person(request)

    def people(self) -> dict[str, str]:
        return {PERSON: self.name}

    def try_password(self, password: str, address: str) -> bool:
        """429 : trop d'essais depuis cette adresse, ou trop à la fois. Un inconnu qui insiste ne bloque
        que la sienne."""
        self.tries.count(address)
        if not self.slots.acquire(timeout=WAIT_S):
            raise HTTPException(429, "trop d'essais en même temps : réessayer")
        try:
            return hmac.compare_digest(digest_of(password, self.salt), self.digest)
        finally:
            self.slots.release()

    def open_login(self, conn) -> str:
        """Une connexion neuve : rend son cookie, dont yah ne garde que l'empreinte."""
        token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM logins WHERE expires_at <= now() OR password_key <> %s", (self.key,))
        conn.execute("INSERT INTO logins (token_sha256, password_key, expires_at) VALUES (%s, %s, now() + make_interval(secs => %s))",
                     (_sha256(token), self.key, SESSION_S))
        return token

    def close_login(self, conn, token: str) -> None:
        conn.execute("DELETE FROM logins WHERE token_sha256 = %s", (_sha256(token),))


def _sha256(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


Entry = ByAccess | ByPassword


def login_link(target: str) -> str:
    return f"/entrer?vers={urllib.parse.quote(target, safe='')}"


def digest_of(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, dklen=32, **SCRYPT)


def new_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    return "scrypt:" + ":".join(base64.urlsafe_b64encode(one).decode() for one in (salt, digest_of(password, salt)))


def parse_hash(value: str) -> tuple[bytes, bytes]:
    try:
        kind, salt, digest = value.split(":")
        found = base64.urlsafe_b64decode(salt), base64.urlsafe_b64decode(digest)
    except ValueError:
        kind, found = "", (b"", b"")
    if kind != "scrypt" or len(found[0]) != 16 or len(found[1]) != 32:
        raise RuntimeError("YAH_PASSWORD_HASH : l'empreinte rendue par « yah password » attendue")
    return found


def people_from_env(variable: str, is_email: bool = True) -> dict[str, str]:
    """YAH_PEOPLE, YAH_MEMBERS : « adresse=Nom,adresse=Nom » → {adresse en minuscules: Nom}. Un autre identifiant garde sa casse."""
    people = {}
    for one in filter(None, (one.strip() for one in os.environ.get(variable, "").split(","))):
        email, _, name = one.partition("=")
        if not email or not name:
            raise RuntimeError(f"{variable} : « adresse=Nom » attendu, pas {one!r}")
        people[email.strip().lower() if is_email else email.strip()] = name.strip()
    return people


def from_env() -> Entry:
    by_access = any(os.environ.get(name) for name in ("YAH_ACCESS_ISSUER", "YAH_ACCESS_AUDIENCE"))
    password_hash = os.environ.get("YAH_PASSWORD_HASH")
    if by_access and password_hash:
        raise RuntimeError("deux entrées réglées (Cloudflare Access et YAH_PASSWORD_HASH) : n'en garder qu'une")
    if by_access:
        return ByAccess(Access.from_env(), people_from_env("YAH_PEOPLE"), people_from_env("YAH_MEMBERS"))
    if not password_hash:
        raise RuntimeError("aucune entrée réglée : YAH_ACCESS_ISSUER et YAH_ACCESS_AUDIENCE, ou YAH_PASSWORD_HASH (yah/entry.py)")
    name = os.environ.get("YAH_PERSON", "").strip()
    if not name:
        raise RuntimeError("YAH_PERSON manque : le nom de la personne")
    return ByPassword(name, password_hash)
