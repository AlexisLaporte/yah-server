"""Le commun : ce qui relie des personnes, chacune dans son espace (space.py). Il vit dans sa propre base, à part de tous les espaces :
les comptes, les liens, ce que chacun ouvre à l'autre, les demandes de l'un à l'autre. Aucune machine, aucun agent ne l'écrit en direct.
Pas encore branché : aucune page ne s'en sert."""
from pathlib import Path

from ..db import Schema
from ..grants import ALL

SCHEMA = Schema(
    migrations=Path(__file__).parent / "migrations",
    tables={
        "accounts": {"SELECT": ALL, "INSERT": ("name",), "UPDATE": ("name", "closed_at")},
        "identities": {"SELECT": ALL, "INSERT": ("issuer", "sub", "account_id")},
        "signins": {"SELECT": ALL, "INSERT": ("state_sha256", "nonce", "verifier", "target", "expires_at"), "DELETE": ALL},
        "sittings": {"SELECT": ALL, "INSERT": ("token_sha256", "account_id", "authenticated_at", "expires_at"), "DELETE": ALL},
        "links": {"SELECT": ALL, "INSERT": ("asker", "asked"), "UPDATE": ("accepted_at", "cut_at", "cut_by")},
        "openings": {"SELECT": ALL, "INSERT": ("link_id", "owner", "role_key"), "DELETE": ALL},
        "requests": {"SELECT": ALL, "INSERT": ("link_id", "author", "author_role", "dest", "dest_role", "title", "text", "due", "status", "sent_at"),
                     "UPDATE": ("status", "passed_to", "result", "sent_at", "closed_at")},
        "schema_migrations": {"SELECT": ALL},
    },
    sequences={"commons_seq": ("USAGE",)},
)
