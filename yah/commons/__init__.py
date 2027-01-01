"""Le commun : ce qui relie des personnes, chacune dans son espace (space.py). Il vit dans sa propre base, à part de tous les espaces :
les comptes, les liens, ce que chacun ouvre à l'autre, les demandes de l'un à l'autre, les projets partagés. Une session n'y écrit qu'au nom du
compte de son espace : une demande à relire (links.propose), et les tâches des projets où sa personne l'a fait entrer (shared.py).
Les comptes et les connexions servent au service en ligne (host.py) ; les liens et les demandes ont la leur (between.py)."""
from pathlib import Path

from ..db import Schema
from ..grants import ALL

SCHEMA = Schema(
    migrations=Path(__file__).parent / "migrations",
    tables={
        "accounts": {"SELECT": ALL, "INSERT": ("name",), "UPDATE": ("name", "closed_at")},
        "identities": {"SELECT": ALL, "INSERT": ("issuer", "sub", "account_id")},
        "signins": {"SELECT": ALL, "INSERT": ("state_sha256", "nonce", "verifier", "target", "expires_at", "entry_id"), "DELETE": ALL},
        "sittings": {"SELECT": ALL, "INSERT": ("token_sha256", "account_id", "authenticated_at", "expires_at"), "DELETE": ALL},
        "assistants": {"SELECT": ALL, "INSERT": ("account_id", "client_id"), "DELETE": ALL},
        "links": {"SELECT": ALL, "INSERT": ("asker", "asked"), "UPDATE": ("accepted_at", "cut_at", "cut_by")},
        "invitations": {"SELECT": ALL, "INSERT": ("author", "code_sha256", "expires_at"), "DELETE": ALL},
        "openings": {"SELECT": ALL, "INSERT": ("link_id", "owner", "role_key"), "DELETE": ALL},
        "requests": {"SELECT": ALL, "INSERT": ("link_id", "author", "author_role", "dest", "dest_role", "title", "text", "due", "status", "sent_at"),
                     "UPDATE": ("status", "passed_to", "result", "sent_at", "closed_at", "handed_at")},
        "projects": {"SELECT": ALL, "INSERT": ("name", "author"), "UPDATE": ("closed_at",)},
        "members": {"SELECT": ALL, "INSERT": ("project_id", "account_id"), "DELETE": ALL},
        "seats": {"SELECT": ALL, "INSERT": ("project_id", "account_id", "role_key"), "DELETE": ALL},
        "project_tasks": {"SELECT": ALL, "INSERT": ("project_id", "title", "text", "author", "author_role", "carrier", "carrier_role", "due", "handed_at"),
                          "UPDATE": ("carrier", "carrier_role", "status", "waits_for", "result", "closed_at", "handed_at")},
        "mailings": {"SELECT": ALL, "INSERT": ("account_id", "address", "stopped_at"), "UPDATE": ("address", "stopped_at", "tried_at")},
        "mail_marks": {"SELECT": ALL, "INSERT": ("account_id", "owner", "group_name", "upto"), "UPDATE": ("upto",), "DELETE": ALL},
        "entries": {"SELECT": ALL, "INSERT": ("author", "group_name", "address", "secret_sha256", "expires_at"),
                    "UPDATE": ("address", "cancelled_at", "issuer", "sub", "arrival_sha256", "arrived_at", "used_by", "link_made", "device", "entered_at")},
        "schema_migrations": {"SELECT": ALL},
    },
    sequences={"commons_seq": ("USAGE",)},
)
