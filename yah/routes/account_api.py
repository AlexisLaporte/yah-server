"""Ce qui entoure les tâches et les agents dans l'application : la recherche, les réglages, la pause, les archives. Réservé à la personne, comme toute l'API du
site (site.py)."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from .. import archiving, delivery, preferences, push, search
from ..moves import begin
from ..preferences import Rules
from ..rules import TRANSVERSE, ms
from ..site import Shown
from .edit import Person, same_origin
from .manage import signed
from .site import Reader

router = APIRouter()
WRITES = {"dependencies": [Depends(same_origin)]}
MAX_QUERY = 200


@router.get("/api/search")
def find(request: Request, person: Reader, q: Annotated[str, Query(max_length=MAX_QUERY)] = "") -> search.Found:
    with request.app.state.pool.connection() as conn:
        return search.everywhere(conn, q)


# ---------- Les réglages ----------

class RuleChange(Shown):
    rule: str
    before: bool | int | str
    after: bool | int | str


class RulesVersion(Shown):
    version: int
    by: str
    at: int
    changes: list[RuleChange]


class Paused(Shown):
    since: int
    by: str


class Device(Shown):
    """Un appareil inscrit aux notifications de cette organisation."""
    # SHA-256, en hexadécimal, de l'adresse d'envoi que tient son navigateur.
    id: str
    label: str | None
    since: int
    lastSentAt: int | None
    # Son dernier envoi n'est pas parti : il ne reçoit peut-être plus rien.
    isRefused: bool


class Settings(Shown):
    # À rendre avec un changement : 409 si elle n'est plus en vigueur.
    version: int
    rules: Rules
    history: list[RulesVersion]
    # Tous ses agents sont en pause : rien ne leur est remis.
    paused: Paused | None
    # Pour les notifications de ce navigateur.
    pushKey: str | None
    devices: list[Device]


class NewRules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    rules: Rules


class Pausing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool


@router.get("/api/settings")
def settings_of(request: Request, person: Reader) -> Settings:
    with request.app.state.pool.connection() as conn:
        found, paused = preferences.latest(conn), delivery.public(delivery.load(conn))["paused"]
        history = [RulesVersion(version=one["version"], by=one["who"], at=ms(one["at"]), changes=[RuleChange(rule=rule, before=before, after=after) for rule, before, after in one["changes"]])
                   for one in preferences.history(conn)]
        devices = [Device(id=one["id"], label=one["label"], since=ms(one["created_at"]), lastSentAt=one["last_sent_at"] and ms(one["last_sent_at"]), isRefused=one["is_refused"])
                   for one in push.devices(conn)]
    return Settings(version=found.version, rules=found.rules, history=history, paused=paused and Paused(**paused), pushKey=request.app.state.push.public_key, devices=devices)


@router.post("/api/settings", **WRITES)
def change(given: NewRules, request: Request, person: Reader) -> Settings:
    write_rules(request, person, given.rules, given.version)
    return settings_of(request, person)


def write_rules(request: Request, person: Person, rules: Rules, version: int) -> None:
    with request.app.state.pool.connection() as conn:
        with conn.transaction():
            begin(conn)
            preferences.write(conn, rules, signed(person), version)
        preferences.load(conn)
    request.app.state.marks.advance("threads")


@router.post("/api/settings/pause", **WRITES)
def pause(given: Pausing, request: Request, person: Reader) -> Settings:
    write_pause(request, person, given.on)
    return settings_of(request, person)


def write_pause(request: Request, person: Person, on: bool) -> None:
    with request.app.state.pool.connection() as conn, conn.transaction():
        delivery.set_pause(conn, on, f"{person.name} (page)")


# ---------- Les archives ----------

class ArchivedGroup(Shown):
    name: str
    version: int
    agents: int
    by: str
    at: int


class ArchivedAgent(Shown):
    """Archivé seul, dans un groupe encore actif."""
    name: str
    longName: str | None
    group: str
    by: str
    at: int


class Archives(Shown):
    groups: list[ArchivedGroup]
    agents: list[ArchivedAgent]


@router.get("/api/archives")
def archives(request: Request, person: Reader) -> Archives:
    with request.app.state.pool.connection() as conn:
        groups, agents = archiving.groups(conn), archiving.agents(conn)
    return Archives(
        groups=[ArchivedGroup(name=row["name"], version=row["version"], agents=row["roles"], by=row["author_role"] or row["author_machine"], at=ms(row["at"])) for row in groups],
        agents=[ArchivedAgent(name=row["name"], longName=row["long_name"], group=row["group_name"] or TRANSVERSE, by=row["author_role"] or row["author_machine"], at=ms(row["at"]))
                for row in agents])
