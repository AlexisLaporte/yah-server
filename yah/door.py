"""La porte des machines d'un espace du service en ligne (host.py) : une seconde adresse, derrière Cloudflare Access, pour celles qui
entrent encore par leur jeton durable. Access est vérifié avant tout, et n'admet que les jetons de service nommés ici, pas une personne ; le jeton durable ne
vaut que là, pour les seules routes de ROUTES, et cet espace n'a alors plus d'adresse sous /m/. Un navigateur est renvoyé à l'adresse du service.
Une autre organisation de la même personne y entre aussi, sous /m/<nom>, avec ses jetons à elle ; celle d'une autre personne, jamais.

YAH_DOOR           facultatif, « espace=https://nom » ; demande alors YAH_ACCESS_ISSUER et YAH_ACCESS_AUDIENCE (access.py)
YAH_DOOR_SERVICES  les jetons de service d'Access admis (leur « Client ID »), séparés par des virgules
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import jwt
from fastapi import HTTPException, Request
from psycopg.conninfo import conninfo_to_dict
from starlette.routing import compile_path

from . import settings
from .access import Access
from .entry import ASSERTION

ADDRESS = re.compile(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)+)")
# Tout ce qu'une machine, ou un agent, demande à yah. Une route neuve s'ajoute ici, ou reste fermée.
ROUTES = """
GET /actors
GET PUT /actors/{name}
GET PUT /actors/{name}/card
GET /actors/{name}/history
GET /actors/{name}/views
POST /batch
GET /delivery
GET /history
GET /machines/{machine}/closings
POST /machines/{machine}/closings/{number}/refuse
POST /machines/{machine}/closings/{number}/take
GET /machines/{machine}/openings
POST /machines/{machine}/openings/{number}/refuse
POST /machines/{machine}/openings/{number}/take
SOCKET /machines/{machine}/screens/live
PUT /machines/{machine}/sessions
GET /machines/{machine}/talks
PUT /machines/{machine}/talks/{sid}
GET POST /mcp
GET /models
GET /preferences
GET /projects
GET PUT /projects/{group}
GET /projects/{group}/history
PUT /projects/{group}/color
GET PUT /projects/{group}/{kind}
GET /reservations
GET /sessions
GET /team
GET /texts
GET POST /threads
GET PATCH /threads/{number}
POST /threads/{number}/close
POST /threads/{number}/messages
POST /threads/{number}/read
POST /threads/{number}/hand-over
POST /threads/{number}/put-off
POST /threads/{number}/reopen
GET /tools
POST /tools/{name}
"""
OPEN = [(set(line.split()[:-1]), compile_path(line.split()[-1])[0]) for line in ROUTES.strip().splitlines()]


def is_open(method: str, path: str) -> bool:
    return any(method in methods and pattern.match(path) for methods, pattern in OPEN)


@dataclass(frozen=True)
class Door:
    space: str
    authority: bytes
    access: Access
    services: frozenset[str]

    def admit(self, request: Request) -> None:
        try:
            claims = self.access.verify(request.headers.get(ASSERTION, ""))
        except (jwt.PyJWTError, jwt.PyJWKClientError):
            raise HTTPException(401, "assertion Cloudflare Access absente ou refusée") from None
        if claims.get("common_name") not in self.services or "email" in claims:
            raise HTTPException(401, "cette adresse est celle des machines")


def door(space: str, address: str, access: Access, services: list[str]) -> Door:
    found = ADDRESS.fullmatch(address)
    if not space or found is None or address == settings.origin():
        raise RuntimeError("YAH_DOOR : « espace=https://nom » attendu, à une autre adresse que YAH_ORIGIN")
    if not services:
        raise RuntimeError("YAH_DOOR_SERVICES manque : les jetons de service d'Access admis à la porte")
    return Door(space, found[1].encode(), access, frozenset(services))


def check(found: Door | None, spaces: list[str]) -> None:
    if found and found.space not in spaces:
        raise RuntimeError(f"YAH_DOOR : aucun espace « {found.space} »")


def from_env() -> Door | None:
    given = os.environ.get("YAH_DOOR", "").strip()
    if not given:
        return None
    space, _, address = given.partition("=")
    return door(space, address, Access.from_env(), [one.strip() for one in os.environ.get("YAH_DOOR_SERVICES", "").split(",") if one.strip()])


def is_further(database: str) -> bool:
    """Cette base est celle d'une autre organisation de la personne à qui est la porte : là seulement, une machine reçoit encore un jeton durable (cli.py), faute de
    pouvoir s'y inscrire par une clé. Il ne vaut que derrière Access, comme celui de la première."""
    space = os.environ.get("YAH_DOOR", "").partition("=")[0].strip()
    spaces = json.loads(Path(os.environ["YAH_SPACES"]).read_text())
    keeper = next((one["account"] for one in spaces if one["name"] == space), None)
    return any(one["account"] == keeper and one.get("home", True) is False and conninfo_to_dict(one["database"]).get("dbname") == database for one in spaces)
