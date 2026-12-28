"""Le service de connexion (OpenID Connect) : où envoyer la personne, et qui en revient.
Pas encore branché : aucune page ne s'en sert, et ces réglages n'ont pas d'effet.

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
from collections.abc import Callable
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


class Oidc:
    def __init__(self, issuer: str, client_id: str, secret: str, keys=None, transport: Post = post):
        if not issuer.startswith("https://") or issuer.endswith("/"):
            raise RuntimeError("YAH_OIDC_ISSUER : https://…, sans barre finale")
        self.issuer, self.client_id, self.secret, self.transport = issuer, client_id, secret, transport
        self.keys = keys or jwt.PyJWKClient(f"{issuer}/jwks", cache_keys=True, timeout=10, headers={"User-Agent": "yah"})

    @classmethod
    def from_env(cls) -> "Oidc":
        names = ("YAH_OIDC_ISSUER", "YAH_OIDC_CLIENT_ID", "YAH_OIDC_CLIENT_SECRET")
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"réglages manquants : {', '.join(missing)} (yah/oidc.py les décrit)")
        return cls(*(os.environ[name] for name in names))

    def link(self, state: str, nonce: str, verifier: str, again: bool) -> str:
        """Où l'envoyer. `again` : elle prouve de nouveau qui elle est, même déjà connectée."""
        asked = {"client_id": self.client_id, "redirect_uri": settings.origin() + RETURN, "response_type": "code", "scope": "openid",
                 "state": state, "nonce": nonce, "acr_values": STRONG, "code_challenge": challenge(verifier), "code_challenge_method": "S256"}
        return f"{self.issuer}/auth?{urllib.parse.urlencode(asked | ({'prompt': 'login', 'max_age': '0'} if again else {}))}"

    def prove(self, code: str, nonce: str, verifier: str) -> Proven:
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
        return Proven(self.issuer, claims["sub"], at)
