"""Les membres de l'organisation d'une personne, pour l'application (site/) : qui y est, à quelle place dans quel groupe, et qui est invité.

Aujourd'hui une organisation est l'espace d'une personne, et ses membres, ceux à qui elle est liée. Elle seule lit cette page, sur son compte. Elle y donne
ou retire une place, ouvre une tâche seule ou la ferme, comme par les formulaires de /groupes (groups_page.py), et chaque geste rend la liste après lui. Elle y invite
aussi par un lien, avec la règle de entry_page.py ; un départ est un lien coupé (leaving.py).
Éteint tant que les places ne sont pas allumées : l'adresse répond alors 404. Inviter l'est de même sans YAH_INVITATIONS=1.
"""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from . import alone, entry_page, humans, members, settings
from .commons import entries, links, signin
from .db import BUSY
from .forms import WRITES, Given, Inside, for_app
from .moves import Speaker
from .routes.edit import HEADERS
from .rules import PERSON, RECENT, Refused
from .tools.words import plain

API = "/api/membres"
PATHS = {API, *(f"{API}/{one}" for one in ("place", "retirer", "ouvrir", "fermer", "inviter", "annuler"))}


class Placed(Given):
    """Une personne, ou plusieurs d'un coup, à cette place ; ou à une autre si elle y est déjà. Toutes, ou aucune."""
    accounts: list[int] = Field(min_length=1, max_length=50)
    group: str = Field(min_length=1)
    place: Literal["intervenant", "observateur"]


class Removed(Given):
    account: int
    group: str = Field(min_length=1)


class Shut(Given):
    account: int
    id: int


class Opened(Shut):
    # Le dernier message que la page montrait : elle ouvre ce qu'elle a lu.
    upTo: int


class Invited(Given):
    group: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=254)


class Cancelled(Given):
    id: int


@contextmanager
def refusals() -> Iterator[None]:
    """Une règle non tenue, ou un espace occupé, dits à l'application."""
    try:
        yield
    except Refused as error:
        raise HTTPException(422, str(error)) from None
    except BUSY:
        raise HTTPException(503, "cet espace est occupé : recommence dans un instant") from None


def pages(commons_pool: Callable, seated: Callable, inside: Inside) -> APIRouter:
    router, known = APIRouter(), for_app(seated)

    def owner(request: Request):
        """La personne de l'espace."""
        me = known(request)
        if not settings.has_places():
            raise HTTPException(404, "aucune page à cette adresse")
        if inside.of(me.account) is None:
            raise HTTPException(409, "ce compte n'a pas encore d'espace")
        return me

    Owner = Annotated[signin.Sitting, Depends(owner)]

    @router.get(API)
    def listed(me: Owner) -> JSONResponse:
        """`account` nomme une personne dans les gestes ; `link`, ce qui se coupe pour la faire partir."""
        return shown(me)

    def shown(me, **more: object) -> JSONResponse:
        with commons_pool().connection() as conn:
            people = links.people(conn, me.account)
            invited = entries.waiting(conn, me.account) if settings.has_invitations() else []
        with inside.opened(me.account) as conn:
            held = [{"account": one["id"], "name": one["name"], "link": one["link"],
                     "groups": [{"group": each.group, "place": each.place, "since": day(each.added_at)} for each in members.of(conn, one["id"], one["link"])],
                     "tasks": [{"id": each.task, "title": title, "since": day(each.added_at)} for each, title in lone(conn, one)]} for one in people]
            roles = conn.execute("SELECT count(*) AS active, count(*) FILTER (WHERE is_private) AS private FROM actors WHERE kind = 'role' AND status = 'active'").fetchone()
            groups = humans.groups(conn)
        return JSONResponse({**more, "canInvite": settings.has_invitations(), "members": held, "groups": groups, "places": list(members.TABLES), "roles": roles,
                             "invited": [{"id": one["id"], "group": one["group_name"], "address": one["address"], "expiresAt": day(one["expires_at"])} for one in invited]}, headers=HEADERS)

    def act(me, gesture: Callable, left: int | None = None) -> JSONResponse:
        """`gesture(conn, who)` dans son propre espace, signé d'elle depuis son compte ; puis la liste, telle qu'elle est après lui. `left` : le compte à qui il a fermé
        quelque chose ; un lien né d'une invitation se coupe avec son dernier accès."""
        with refusals(), inside.opened(me.account, writes=True) as space:
            gesture(space, Speaker(PERSON, "page", None, f"compte {me.account}"))
        if left is not None:
            entry_page.loosen(commons_pool(), inside, me.account, left)
        return shown(me)

    def check_recent(me) -> None:
        if not me.is_fresh:
            raise HTTPException(403, "reconnecte-toi avant d'ouvrir quelque chose à quelqu'un", RECENT)

    def linked(me, accounts: list[int]) -> list[dict]:
        """Ceux à qui elle va ouvrir quelque chose : liés à elle maintenant, et elle connectée il y a peu."""
        check_recent(me)
        with commons_pool().connection() as conn:
            known = {one["id"]: one for one in links.people(conn, me.account)}
        if not set(accounts) <= known.keys():
            raise HTTPException(404, "tu n'es pas lié à cette personne : fais-le d'abord, sur « Entre vous »")
        return [known[one] for one in dict.fromkeys(accounts)]

    @router.post(f"{API}/place", **WRITES)
    def place(given: Placed, me: Owner) -> JSONResponse:
        people = linked(me, given.accounts)

        def bring(conn, who: Speaker) -> None:
            for one in people:
                humans.add(conn, one["id"], one["link"], one["name"], given.group, given.place, who)
        return act(me, bring)

    @router.post(f"{API}/ouvrir", **WRITES)
    def open_task(given: Opened, me: Owner) -> JSONResponse:
        (one,) = linked(me, [given.account])
        return act(me, lambda conn, who: alone.open_to(conn, who, one["id"], one["link"], one["name"], given.id, given.upTo))

    @router.post(f"{API}/retirer", **WRITES)
    def remove(given: Removed, me: Owner) -> JSONResponse:
        """Fermer ne demande rien de plus que d'être elle."""
        return act(me, lambda conn, who: humans.remove(conn, given.account, given.group, who), left=given.account)

    @router.post(f"{API}/fermer", **WRITES)
    def shut_task(given: Shut, me: Owner) -> JSONResponse:
        return act(me, lambda conn, who: alone.shut(conn, who, given.account, given.id), left=given.account)

    @router.post(f"{API}/inviter", dependencies=[*WRITES["dependencies"], Depends(entry_page.lit)])
    def invite(given: Invited, me: Owner) -> JSONResponse:
        """Avec la liste, `link` : le lien à envoyer soi-même, rendu cette seule fois."""
        check_recent(me)
        with refusals(), commons_pool().connection() as conn, conn.transaction():
            links.begin(conn)
            link, until = entry_page.invited(conn, inside, me.account, given.group, plain(given.address).strip())
        return shown(me, link=link, until=day(until))

    @router.post(f"{API}/annuler", dependencies=[*WRITES["dependencies"], Depends(entry_page.lit)])
    def cancel(given: Cancelled, me: Owner) -> JSONResponse:
        """Une entrée commencée et pas finie se défait aussi."""
        with refusals():
            with commons_pool().connection() as conn, conn.transaction():
                links.begin(conn)
                row = entries.cancel(conn, me.account, given.id)
            entry_page.undone(commons_pool(), inside, me.account, row)
        return shown(me)
    return router


def lone(conn, person: dict) -> list[tuple[members.Member, str]]:
    held = members.alone(conn, person["id"], person["link"])
    titles = {row["id"]: row["subject"] for row in conn.execute("SELECT id, subject FROM threads WHERE id = ANY(%s)", ([one.task for one in held],)).fetchall()}
    return [(one, titles[one.task]) for one in held]


def day(at) -> str:
    return at.astimezone(settings.timezone()).date().isoformat()
