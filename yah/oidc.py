"""Le service de connexion (OpenID Connect) : où envoyer la personne, et qui en revient.
Pour le seul service en ligne (host.py) ; sans effet dans une installation à une seule personne.

YAH_OIDC_ISSUER         l'émetteur, tel qu'il s'écrit dans les jetons (https://auth.exemple.org/oidc)
YAH_OIDC_CLIENT_ID      l'application de yah
YAH_OIDC_CLIENT_SECRET  son secret
"""
import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import threading
import time
from collections.abc import Callable, Container
from dataclasses import dataclass

import jwt
from fastapi import HTTPException

from . import settings

RETURN = "/entrer/retour"
# L'écart admis entre les deux horloges.
SKEW_S = 30
ALGORITHMS = ["RS256", "ES256", "ES384"]
# Ce que dit le jeton d'une personne qui a présenté un second facteur (Logto).
STRONG = "urn:logto:acr:mfa"
CLAIMS = ["iss", "sub", "aud", "iat", "exp", "nonce"]
FAILED = "la connexion n'a pas abouti : recommencer"

# (adresse, champs, en-têtes) → réponse JSON
Post = Callable[[str, dict[str, str], dict[str, str]], dict]


@dataclass(frozen=True)
class Proven:
    """Une personne que le service atteste, second facteur présenté. `at` : quand elle l'a prouvé, en secondes ; 0, le service ne le dit pas."""
    issuer: str
    sub: str
    at: int
    # L'adresse de son compte de connexion, si yah l'a demandée (post.py). Contrôle secondaire ; le secret du lien fait foi.
    address: str | None = None


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Le secret de l'application ne suit pas une redirection."""

    def redirect_request(self, *_):
        return None


def post(url: str, fields: dict[str, str], headers: dict[str, str]) -> dict:
    asked = urllib.request.Request(url, urllib.parse.urlencode(fields).encode(), {"Accept": "application/json", "User-Agent": "yah", **headers})
    with urllib.request.build_opener(NoRedirect).open(asked, timeout=10) as answer:
        return json.loads(answer.read(256 * 1024))


class Keys:
    """Les clés publiques d'un service de connexion (Logto, Cloudflare Access). Une seule lecture à la fois, et pas deux en RETRY_S, réussie ou non : un jeton inventé, ou un service muet,
    ne fait attendre personne."""
    FRESH_S, RETRY_S, TIMEOUT_S = 600.0, 30.0, 3.0

    def __init__(self, url: str, read: Callable[[str, float], dict] | None = None, clock: Callable[[], float] = time.monotonic, fresh_s: float = FRESH_S):
        self.url, self.read, self.clock, self.fresh_s = url, read or read_keys, clock, fresh_s
        self.lock = threading.Lock()
        self.known: dict[str, jwt.PyJWK] = {}
        self.read_at = self.asked_at = float("-inf")

    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") not in ALGORITHMS or not isinstance(kid, str):
            raise jwt.InvalidTokenError("algorithme ou clé non admis")
        if (found := self.fresh(kid)) is None:
            if not self.lock.acquire(timeout=self.TIMEOUT_S):
                raise jwt.PyJWKClientError("clés en cours de lecture")
            try:
                if (found := self.fresh(kid)) is None and self.clock() - self.asked_at >= self.RETRY_S:
                    self.asked_at = self.clock()
                    self.known = {one.key_id: one for one in jwt.PyJWKSet.from_dict(self.read(self.url, self.TIMEOUT_S)).keys if one.key_id}
                    self.read_at = self.clock()
                    found = self.fresh(kid)
            finally:
                self.lock.release()
        if found is None:
            raise jwt.PyJWKClientError("clé inconnue")
        return found

    def fresh(self, kid: str) -> jwt.PyJWK | None:
        return self.known.get(kid) if self.clock() - self.read_at < self.fresh_s else None


def read_keys(url: str, timeout: float) -> dict:
    asked = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "yah"})
    with urllib.request.build_opener(NoRedirect).open(asked, timeout=timeout) as answer:
        return json.loads(answer.read(256 * 1024))


@dataclass(frozen=True)
class Bearer:
    """Un jeton d'accès vérifié : la personne, l'application qui le présente, ce qu'il permet (peut-être rien)."""
    sub: str
    client: str
    scopes: frozenset[str]


class Oidc:
    def __init__(self, issuer: str, client_id: str, secret: str, keys=None, transport: Post = post, wants_address: bool = False):
        if not issuer.startswith("https://") or issuer.endswith("/"):
            raise RuntimeError("YAH_OIDC_ISSUER : https://…, sans barre finale")
        self.issuer, self.client_id, self.secret, self.transport = issuer, client_id, secret, transport
        self.keys = keys or Keys(f"{issuer}/jwks")
        self.wants_address = wants_address

    @classmethod
    def from_env(cls, wants_address: bool = False) -> "Oidc":
        names = ("YAH_OIDC_ISSUER", "YAH_OIDC_CLIENT_ID", "YAH_OIDC_CLIENT_SECRET")
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"réglages manquants : {', '.join(missing)} (yah/oidc.py les décrit)")
        return cls(*(os.environ[name] for name in names), wants_address=wants_address)

    def bearer(self, token: str, audience: str, clients: Container[str]) -> Bearer | None:
        """Un jeton que cette personne a donné à une de ces applications, pour cette adresse seulement ; sinon rien."""
        try:
            claims = jwt.decode(token, self.keys.get_signing_key_from_jwt(token), algorithms=ALGORITHMS, issuer=self.issuer, audience=audience,
                                leeway=SKEW_S, options={"require": ["iss", "sub", "aud", "iat", "exp"], "strict_aud": True})
        except (OSError, ValueError, jwt.PyJWTError):
            return None
        sub, client, scope = claims["sub"], claims.get("client_id"), claims.get("scope", "")
        if not (isinstance(sub, str) and sub and isinstance(client, str) and client in clients and isinstance(scope, str)):
            return None
        return Bearer(sub, client, frozenset(scope.split()))

    def knows(self, token: str) -> bool:
        """La clé que nomme ce jeton est-elle déjà en mémoire ? Sinon, le vérifier demande de la lire chez le service de connexion."""
        try:
            return self.keys.fresh(str(jwt.get_unverified_header(token).get("kid"))) is not None
        except jwt.PyJWTError:
            # Illisible : refusé sans rien lire.
            return True

    def link(self, state: str, nonce: str, verifier: str, again: bool, is_new: bool = False) -> str:
        """Où l'envoyer. `again` : elle prouve de nouveau qui elle est, même déjà connectée. `is_new` : elle vient d'une invitation, pour créer son compte ;
        son adresse est alors demandée au retour, et jamais donnée à l'aller, que le service de connexion garde dans son journal."""
        asked = {"client_id": self.client_id, "redirect_uri": settings.origin() + RETURN, "response_type": "code", "scope": "openid email" if self.wants_address or is_new else "openid",
                 "state": state, "nonce": nonce, "acr_values": STRONG, "code_challenge": challenge(verifier), "code_challenge_method": "S256"}
        return f"{self.issuer}/auth?{urllib.parse.urlencode(asked | ({'prompt': 'login', 'max_age': '0'} if again else {}) | ({'first_screen': 'register'} if is_new else {}))}"

    def prove(self, code: str, nonce: str, verifier: str, wants_address: bool = False) -> Proven:
        """Échange le code contre l'identité, et la vérifie. Un refus ne dit pas pourquoi à qui revient."""
        basic = base64.b64encode(":".join(map(urllib.parse.quote_plus, (self.client_id, self.secret))).encode()).decode()
        try:
            answer = self.transport(f"{self.issuer}/token", {"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                                                             "redirect_uri": settings.origin() + RETURN}, {"Authorization": f"Basic {basic}"})
            token = answer["id_token"]
            claims = jwt.decode(token, self.keys.get_signing_key_from_jwt(token), algorithms=ALGORITHMS, issuer=self.issuer, audience=self.client_id,
                                leeway=SKEW_S, options={"require": CLAIMS, "strict_aud": True})
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError, jwt.PyJWTError):
            raise HTTPException(401, FAILED) from None
        if claims.get("acr") != STRONG:
            raise HTTPException(403, "yah demande un second facteur : l'activer, puis recommencer")
        if not hmac.compare_digest(str(claims["nonce"]).encode(), nonce.encode()) or not claims["sub"]:
            raise HTTPException(401, FAILED)
        # Sans cette date, le service a pu rendre une connexion déjà ouverte : elle compte pour ancienne.
        at = claims.get("auth_time", 0)
        if not isinstance(at, int) or at > claims["iat"] + SKEW_S:
            raise HTTPException(401, FAILED)
        address = claims.get("email") if (self.wants_address or wants_address) and claims.get("email_verified") is True else None
        return Proven(self.issuer, claims["sub"], at, address if isinstance(address, str) else None)
