"""La serrure Cloudflare Access, vérifiée par yah lui-même.

Cloudflare Access garde yah devant le jeton de machine (l'une des deux entrées d'entry.py). Une autre
zone Cloudflare qui viserait le serveur sous le même nom pourrait l'éviter : yah vérifie donc sur
chaque route, sauf /health, l'assertion `Cf-Access-Jwt-Assertion` que Access ajoute à toute
requête qu'il laisse passer (signature RS256 par les clés publiques de l'équipe, émetteur,
audience de l'application, expiration). Sans elle, le Bearer resterait la seule garde.

YAH_ACCESS_ISSUER   https://<équipe>.cloudflareaccess.com
YAH_ACCESS_AUDIENCE l'étiquette d'audience (AUD) de l'application Access de yah
"""
import os
from typing import Protocol

import jwt

from .oidc import Keys


class KeySource(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK: ...


class Access:
    def __init__(self, issuer: str, audience: str, keys: KeySource):
        self.issuer, self.audience, self.keys = issuer.rstrip("/"), audience, keys

    @classmethod
    def from_env(cls) -> "Access":
        issuer, audience = os.environ.get("YAH_ACCESS_ISSUER"), os.environ.get("YAH_ACCESS_AUDIENCE")
        if not issuer or not audience:
            raise RuntimeError("YAH_ACCESS_ISSUER et YAH_ACCESS_AUDIENCE manquent : yah vérifie l'assertion Cloudflare Access")
        return cls(issuer, audience, Keys(f"{issuer.rstrip('/')}/cdn-cgi/access/certs", fresh_s=3600.0))

    def verify(self, assertion: str) -> dict:
        """Les revendications de l'assertion ; lève jwt.PyJWTError si elle n'est pas valide."""
        try:
            key = self.keys.get_signing_key_from_jwt(assertion)
        except (OSError, ValueError) as error:
            raise jwt.PyJWKClientError(f"clés de Cloudflare Access illisibles ({type(error).__name__})") from None
        return jwt.decode(
            assertion, key.key, algorithms=["RS256"], audience=self.audience, issuer=self.issuer,
            options={"require": ["exp", "iat", "iss", "aud"]}, leeway=30,
        )
