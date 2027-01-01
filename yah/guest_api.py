"""Ce que voit une personne invitée, pour l'application (site/) : un groupe où une autre l'a fait entrer, ou une seule tâche qu'on lui a ouverte. Ce que montrent
/groupes/chez et /groupes/tache (groups_page.py, ui_groups.py), et rien de plus : les règles restent dans humans.py, et chaque champ rendu se nomme ici.

À chaque requête, le lien entre les deux comptes est relu, puis son entrée dans le groupe ou dans la tâche.
"""
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, Field

from . import digest, humans, members, post, projects, settings, threads
from .commons import links, mailings, signin
from .db import BUSY
from .forms import WRITES, Given, Inside, for_app
from .routes.edit import HEADERS
from .rules import PERSON, Refused
from .tools.words import plain
from .ui_prose import untitled

API = "/api/chez"
PATHS = {f"{API}/{one}" for one in ("groupe", "tache", "demander", "geste")}
# Un groupe inconnu, un compte non lié et une entrée retirée ont la même réponse.
NOWHERE = "aucun groupe à cette adresse pour toi"
CLOSED_WITHOUT_A_WORD = {"faite": "Fait.", "abandonnee": "Abandonnée."}
# Sans caractère invisible : ce que la personne relit est tout ce que lira une session.
Said = Annotated[str, AfterValidator(lambda text: plain(text).strip())]


class Asked(Given):
    account: int
    group: str
    title: Said
    text: Said = ""
    # L'agent du groupe qu'elle voudrait ; nul, la personne chez qui elle est.
    to: str | None = None


class Moved(Given):
    """Dans un groupe (`group`), ou dans la seule tâche ouverte (sans `group`, `id` la nomme). `text` vide : seulement pour clore."""
    account: int
    group: str | None = None
    id: int
    gesture: str = Field(pattern="^(ecrire|faite|abandonnee)$")
    text: Said = ""
    # Demandée pour clore : la tâche telle qu'elle l'a lue.
    version: int | None = None


def link_to(pool, me, account: int) -> dict:
    with pool.connection() as conn:
        found = next((one for one in links.people(conn, me.account) if one["id"] == account), None)
    if found is None:
        raise HTTPException(404, NOWHERE)
    return found


def membership(conn, me, link: dict, group: str) -> members.Member:
    found = next((one for one in members.of(conn, me.account, link["link"]) if one.group == group), None)
    if found is None:
        raise HTTPException(404, NOWHERE)
    return found


def lone(conn, me, link: dict, number: int) -> members.Member:
    found = next((one for one in members.alone(conn, me.account, link["link"]) if one.task == number), None)
    if found is None:
        raise HTTPException(404, NOWHERE)
    return found


def move(conn, member: members.Member, number: int, gesture: str, text: str, version: int | None) -> dict:
    if gesture == "ecrire":
        return humans.answer(conn, member, number, text)
    if version is None:
        raise HTTPException(422, "version attendue : la tâche telle qu'elle a été lue")
    return humans.close(conn, member, number, gesture, text or CLOSED_WITHOUT_A_WORD.get(gesture, ""), version)


def can(one: dict, is_worker: bool) -> list[str]:
    """Les gestes que lui propose cette tâche, ceux de la page (ui_groups.gestures) ; humans.py tranche."""
    if one["status"] != "ouverte" or not is_worker:
        return []
    if one["isShared"] or one["isMine"]:
        return ["ecrire", "faite", "abandonnee"]
    if one["isAlone"]:
        return ["ecrire"]
    if one["isAsked"]:
        return [*(["ecrire"] if one["carrier"] == PERSON else []), "abandonnee"]
    return []


def task(one: dict, owner: str, is_worker: bool) -> dict:
    """`hidden` : pourquoi son texte ne se lit pas ; seulement son état et qui la porte, sauf « avant », dont la suite se lit. `author` : avec son texte seulement."""
    def called(name: str | None) -> str | None:
        return owner if name == PERSON else name
    hidden = "personne" if one["isTyped"] else ("prive" if one["isPrivate"] else "ailleurs") if one["isElsewhere"] else "avant" if one["isBefore"] else None
    return {"id": one["id"], "version": one["version"], "title": f"Une demande de {owner}" if one["isTyped"] else one["title"], "hidden": hidden, "status": one["status"],
            "isLater": one["column"] == "later", "isUrgent": one["priority"] == "P1" and one["status"] == "ouverte", "due": one["due"].isoformat() if one["due"] and one["status"] == "ouverte" else None,
            "carrier": called(one["carrier"]), "isAgent": one["isAgent"], "partner": called(one["partner"]) if one["isShared"] else None, "author": called(one["author"]) if one["text"] else None,
            "isMine": one["isMine"], "isShared": one["isShared"], "isAsked": one["isAsked"], "options": one["options"], "text": one["text"], "result": one["result"],
            "messages": [{"id": each["id"], "author": called(each["author"]), "text": each["text"]} for each in one["messages"] if each["text"]], "can": can(one, is_worker)}


def pages(commons_pool: Callable, seated: Callable, inside: Inside) -> APIRouter:
    router = APIRouter()
    known = for_app(seated)

    def invited(request: Request):
        me = known(request)
        if not settings.has_humans():
            raise HTTPException(404, "aucune page à cette adresse")
        return me

    Me = Annotated[signin.Sitting, Depends(invited)]

    def seen(me, account: int, mark: str, upto: int) -> None:
        with commons_pool().connection() as conn:
            mailings.has_seen(conn, me.account, account, mark, upto)

    @router.get(f"{API}/groupe")
    def group(me: Me, account: int, group: str) -> JSONResponse:
        """`agents` : à qui elle peut demander, avec leurs tâches ouvertes. `brief`, `current` : les deux textes du groupe, nuls s'ils ne sont pas écrits."""
        link = link_to(commons_pool(), me, account)
        with inside.opened(account) as conn:
            member, upto = membership(conn, me, link, group), digest.newest(conn)
            tasks, carriers, texts = humans.tasks(conn, member), humans.carriers(conn, member), humans.group_texts(conn, member)
            color = projects.project_of(conn, group)["color"]
        seen(me, account, group, upto)
        is_open = [one for one in tasks if one["status"] == "ouverte" and one["isAgent"]]
        return JSONResponse({"account": account, "owner": link["name"], "group": member.group, "color": color, "place": member.place, "canWrite": member.is_worker,
                             "agents": [{"name": name, "open": sum(1 for one in is_open if one["carrier"] == name)} for name in carriers],
                             "brief": untitled(texts["brief"]) if "brief" in texts else None, "current": untitled(texts["chantier"]) if "chantier" in texts else None,
                             "tasks": [task(one, link["name"], member.is_worker) for one in tasks]}, headers=HEADERS)

    @router.get(f"{API}/tache")
    def alone_there(me: Me, account: int, id: int) -> JSONResponse:
        link = link_to(commons_pool(), me, account)
        with inside.opened(account) as conn:
            member, upto = lone(conn, me, link, id), digest.newest(conn)
            found = next(iter(humans.tasks(conn, member)), None)
        if found is None:
            raise HTTPException(404, NOWHERE)
        seen(me, account, post.mark_of(member), upto)
        return JSONResponse({"account": account, "owner": link["name"], "task": task(found, link["name"], True)}, headers=HEADERS)

    def act(me, account: int, gesture: Callable) -> dict:
        """`gesture(conn, link)` dans l'espace de l'autre, le lien relu ; rend l'en-tête de la demande."""
        link = link_to(commons_pool(), me, account)
        try:
            with inside.opened(account, writes=True) as space:
                return threads.header(gesture(space, link))
        except Refused as error:
            raise HTTPException(422, str(error)) from None
        except BUSY:
            raise HTTPException(503, "cet espace est occupé : recommence dans un instant") from None

    @router.post(f"{API}/demander", **WRITES)
    def ask(given: Asked, me: Me) -> JSONResponse:
        """À la personne chez qui elle est, qui la confie, ou non, à l'agent voulu."""
        done = act(me, given.account, lambda conn, link: humans.ask(conn, membership(conn, me, link, given.group), given.title, given.text or None, given.to))
        inside.notify(given.account, done)
        return group(me, given.account, given.group)

    @router.post(f"{API}/geste", **WRITES)
    def gesture(given: Moved, me: Me) -> JSONResponse:
        act(me, given.account, lambda conn, link: move(conn, lone(conn, me, link, given.id) if given.group is None else membership(conn, me, link, given.group),
                                                       given.id, given.gesture, given.text, given.version))
        return alone_there(me, given.account, given.id) if given.group is None else group(me, given.account, given.group)
    return router
