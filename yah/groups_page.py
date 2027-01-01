"""Les groupes à plusieurs personnes, dans le service en ligne (host.py) : la seule porte d'un compte vers l'espace d'un autre. Les règles sont dans
humans.py ; le rendu, dans ui_groups.py.

Aucune requête d'un humain n'entre dans l'application de l'espace où il est invité : ce module lit et écrit dans sa base, par humans.py seulement.
À chaque requête, le lien entre les deux comptes est relu, puis son entrée dans le groupe : couper l'un ou l'autre ferme aussitôt.
Éteint tant que YAH_HUMANS ne vaut pas « 1 » : toutes ces adresses répondent alors 404.
"""
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import alone, digest, entry_page, forms, guest_api, humans, members, post, projects, settings, threads, ui_groups
from .commons import links, mailings
from .db import BUSY
from .forms import Inside, back_to, first, number, said_by, text_of
from .gestures import Speaker
from .guest_api import NOWHERE, link_to, lone, membership
from .routes.shell import shell
from .routes.edit import HEADERS, respond
from .rules import PERSON, Refused
from .ui import note, project_link

HOME = ui_groups.HOME
PATHS = {HOME, *(f"{HOME}/{one}" for one in ("chez", "tache", "membres", "taches", "demander", "geste"))}
# Ce que l'application (site/) lit pour montrer ces groupes dans ses pages ; éteint, elle répond qu'il n'y a rien.
API = "/api/groupes"
SAID = {"entre": "Cette personne est dans le groupe.", "sorti": "Cette personne n'y est plus.", "demandee": "Demande envoyée.", "fait": "C'est enregistré."}
BUSY_SAID = note("bad", "Cet espace est occupé : recommence dans un instant.")


def lit() -> None:
    if not settings.has_humans():
        raise HTTPException(404, "aucune page à cette adresse")


def pages(commons_pool: Callable, seated: Callable, inside: Inside) -> APIRouter:
    router = APIRouter(dependencies=[Depends(lit)])

    def linked(me) -> list[dict]:
        with commons_pool().connection() as conn:
            return links.people(conn, me.account)

    def entered(me, people: list[dict]) -> list[tuple[dict, str]]:
        """Les groupes où d'autres l'ont fait entrer, avec la personne chez qui ils sont."""
        there = []
        for one in people:
            if inside.of(one["id"]):
                with inside.opened(one["id"]) as conn:
                    there += [(one, member.group) for member in members.of(conn, me.account, one["link"])]
        return there

    def opened_to(me, people: list[dict]) -> list[tuple[dict, members.Member, dict]]:
        """Les tâches que d'autres lui ont ouvertes seules (alone.py), telles qu'elle les lit."""
        found = []
        for one in people:
            if inside.of(one["id"]):
                with inside.opened(one["id"]) as conn:
                    found += [(one, member, task) for member in members.alone(conn, me.account, one["link"]) for task in humans.tasks(conn, member)]
        return found

    def home(me, said: str = "", status: int = 200, chosen: str = "") -> HTMLResponse:
        """Les groupes de la personne, avec leurs humains ; et ceux où d'autres l'ont fait entrer."""
        people = linked(me)
        mine, groups, there = [], [], entered(me, people)
        if inside.of(me.account):
            with inside.opened(me.account) as conn:
                mine, groups = members.members(conn), humans.groups(conn)
        return respond(ui_groups.home(me, people, groups, mine, there, opened_to(me, people), said, inside.of(me.account) is not None, chosen), status)

    def group_page(me, account: int, group: str, said: str = "", status: int = 200, draft: dict | None = None) -> HTMLResponse:
        link = link_to(commons_pool(), me, account)
        with inside.opened(account) as conn:
            member, upto = membership(conn, me, link, group), digest.newest(conn)
            tasks, carriers, texts = humans.tasks(conn, member), humans.carriers(conn, member), humans.group_texts(conn, member)
            color = projects.project_of(conn, group)["color"]
        with commons_pool().connection() as conn:
            mailings.has_seen(conn, me.account, account, group, upto)
        return respond(ui_groups.group(me, link, member, tasks, carriers, texts, said, draft or {}, color, inside.of(me.account) is not None), status)

    def task_page(me, account: int, number_: int, said: str = "", status: int = 200, draft: dict | None = None) -> HTMLResponse:
        link = link_to(commons_pool(), me, account)
        with inside.opened(account) as conn:
            member, upto = lone(conn, me, link, number_), digest.newest(conn)
            task = next(iter(humans.tasks(conn, member)), None)
        if task is None:
            raise HTTPException(404, NOWHERE)
        with commons_pool().connection() as conn:
            mailings.has_seen(conn, me.account, account, post.mark_of(member), upto)
        return respond(ui_groups.single(me, link, member, task, said, draft or {}, inside.of(me.account) is not None), status)

    @router.get(HOME)
    def show(request: Request, ok: str = "", avec: str = ""):
        me = seated(request, HOME)
        # Sans espace à elle, une personne arrive droit dans son groupe quand elle n'en a qu'un.
        if inside.of(me.account) is None and len(there := entered(me, linked(me))) == 1 and not opened_to(me, linked(me)):
            return RedirectResponse(ui_groups.link_to(there[0][0]["id"], there[0][1]), status_code=303, headers=HEADERS)
        return home(me, note("good", SAID[ok]) if ok in SAID else "", chosen=avec)

    @router.get(f"{HOME}/chez")
    def there(request: Request, c: int = 0, g: str = "", ok: str = "") -> HTMLResponse:
        me = seated(request, HOME)
        # La page de l'application lit ensuite guest_api, qui refait les mêmes contrôles.
        return respond(shell()) if settings.has_screens_suite() else group_page(me, c, g, note("good", SAID[ok]) if ok in SAID else "")

    @router.get(f"{HOME}/tache")
    def alone_there(request: Request, c: int = 0, n: int = 0, ok: str = "") -> HTMLResponse:
        me = seated(request, HOME)
        return respond(shell()) if settings.has_screens_suite() else task_page(me, c, n, note("good", SAID[ok]) if ok in SAID else "")

    @router.post(f"{HOME}/taches")
    async def open_task(request: Request):
        """La personne de l'espace seule, dans son compte, et connectée il y a peu pour ouvrir ; sur le texte qu'elle a lu (`upTo`)."""
        def work(conn, me, fields):
            account, one, gesture = number(fields, "account"), number(fields, "id"), first(fields, "gesture")
            who = Speaker(PERSON, "page", None, f"compte {me.account}")
            if gesture == "fermer":
                def shut(me):
                    with inside.opened(me.account, writes=True) as space:
                        alone.shut(space, who, account, one)
                    entry_page.loosen(commons_pool(), inside, me.account, account)
                    return RedirectResponse(f"/boite/{one}", status_code=303, headers=HEADERS)
                return safely(shut)
            if gesture != "ouvrir":
                raise HTTPException(422, "geste inconnu")
            link = next((each for each in links.people(conn, me.account) if each["id"] == account), None)
            if link is None:
                raise HTTPException(404, "tu n'es pas lié à cette personne : fais-le d'abord, sur « Entre vous »")
            shown = number(fields, "upTo")

            def bring(me):
                if not me.is_fresh:
                    return RedirectResponse(f"/entrer?vers={HOME}", status_code=303)
                with inside.opened(me.account, writes=True) as space:
                    alone.open_to(space, who, account, link["link"], link["name"], one, shown)
                return RedirectResponse(f"/boite/{one}", status_code=303, headers=HEADERS)
            return safely(bring)
        return await forms.act(request, commons_pool, seated, HOME, work, lambda me, said, status, fields: home(me, said, status))

    @router.post(f"{HOME}/membres")
    async def change_members(request: Request):
        """La personne de l'espace seule, dans son compte, et connectée il y a peu pour ouvrir."""
        def work(conn, me, fields):
            account, group, gesture = number(fields, "account"), first(fields, "group"), first(fields, "gesture")
            if gesture == "retirer":
                def leave(me):
                    with inside.opened(me.account, writes=True) as space:
                        humans.remove(space, account, group, Speaker(PERSON, "page", None, f"compte {me.account}"))
                    entry_page.loosen(commons_pool(), inside, me.account, account)
                    if first(fields, "from") == "equipe":
                        return RedirectResponse(f"{project_link(group)}?voir=equipe", status_code=303, headers=HEADERS)
                    return back_to(HOME, ok="sorti")
                return safely(leave)
            if gesture != "ajouter":
                raise HTTPException(422, "geste inconnu")
            known, wanted = {str(one["id"]): one for one in links.people(conn, me.account)}, dict.fromkeys(fields["account"])
            if not wanted.keys() <= known.keys():
                raise HTTPException(404, "tu n'es pas lié à cette personne : fais-le d'abord, sur « Entre vous »")

            def bring(me):
                """Une personne, ou plusieurs d'un coup (`account` répété), à la place dite ; ou à une autre si elle y est déjà. Toutes, ou aucune."""
                if not me.is_fresh:
                    return RedirectResponse(f"/entrer?vers={HOME}", status_code=303)
                with inside.opened(me.account, writes=True) as space:
                    for one in map(known.get, wanted):
                        humans.add(space, one["id"], one["link"], one["name"], group, first(fields, "place") or members.WORKER, Speaker(PERSON, "page", None, f"compte {me.account}"))
                return back_to(HOME, ok="entre")
            return safely(bring)
        return await forms.act(request, commons_pool, seated, HOME, work, lambda me, said, status, fields: home(me, said, status))

    def safely(gesture: Callable) -> Callable:
        """Dans son propre espace ; un refus rend la page avec sa raison."""
        def run(me):
            try:
                return gesture(me)
            except (HTTPException, Refused, *BUSY) as error:
                return home(me, BUSY_SAID if isinstance(error, BUSY) else said_by(error), getattr(error, "status_code", 503 if isinstance(error, BUSY) else 422))
        return run

    async def in_group(request: Request, gesture: Callable, ok: str):
        """`gesture(conn, member, fields)` dans l'espace d'un autre, une fois le lien et l'entrée relus : dans un groupe (`g`), ou dans une seule tâche (`n`)."""
        def work(conn, me, fields):
            account, group, task = number(fields, "c"), first(fields, "g"), number(fields, "n") if "n" in fields else None

            def run(me):
                link = link_to(commons_pool(), me, account)
                try:
                    with inside.opened(account, writes=True) as space:
                        done = threads.header(gesture(space, membership(space, me, link, group) if task is None else lone(space, me, link, task), fields))
                except (HTTPException, Refused, *BUSY) as error:
                    if getattr(error, "detail", None) == NOWHERE:
                        raise
                    draft = {name: values[0] for name, values in fields.items()}
                    where, page = (group, group_page) if task is None else (task, task_page)
                    return page(me, account, where, BUSY_SAID if isinstance(error, BUSY) else said_by(error),
                                getattr(error, "status_code", 503 if isinstance(error, BUSY) else 422), draft)
                if ok == "demandee":
                    inside.notify(account, done)
                return back_to(f"{HOME}/chez", c=account, g=group, ok=ok) if task is None else back_to(f"{HOME}/tache", c=account, n=task, ok=ok)
            return run
        return await forms.act(request, commons_pool, seated, HOME, work, lambda me, said, status, fields: home(me, said, status))

    @router.post(f"{HOME}/demander")
    async def ask(request: Request):
        return await in_group(request, lambda conn, me, fields: humans.ask(conn, me, first(fields, "title"), text_of(fields, "text"), text_of(fields, "to")), "demandee")

    @router.post(f"{HOME}/geste")
    async def move(request: Request):
        def gesture(conn, me, fields):
            wanted = first(fields, "gesture")
            return guest_api.move(conn, me, number(fields, "id"), wanted, first(fields, "text"), None if wanted == "ecrire" else number(fields, "version"))
        return await in_group(request, gesture, "fait")

    every, known = APIRouter(), forms.for_app(seated)
    every.include_router(router)

    @every.get(API)
    def listed(request: Request) -> JSONResponse:
        """Pour l'application."""
        me = known(request)
        there, people = [], linked(me) if settings.has_humans() else []
        for one, group in entered(me, people):
            with inside.opened(one["id"]) as conn:
                color = projects.project_of(conn, group)["color"]
                mine = [task for task in humans.tasks(conn, membership(conn, me, one, group)) if task["isMine"] and task["status"] == "ouverte"]
            there.append({"group": group, "color": color, "owner": one["name"], "href": ui_groups.link_to(one["id"], group),
                          "tasks": [{"id": task["id"], "title": task["title"], "due": task["due"] and task["due"].isoformat(), "isUrgent": task["priority"] == "P1"} for task in mine]})
        lonely = [{"id": task["id"], "title": task["title"], "owner": one["name"], "href": ui_groups.link_of(one["id"], member), "isMine": ui_groups.is_awaited(task),
                   "due": task["due"] and task["due"].isoformat(), "isUrgent": task["priority"] == "P1"} for one, member, task in opened_to(me, people)]
        # `people` : à qui elle peut ouvrir une tâche ; `alone` : celles qu'on lui a ouvertes seules.
        more = {"people": [{"account": one["id"], "name": one["name"]} for one in people], "alone": lonely} if settings.has_places() else {}
        return JSONResponse({"isOpen": settings.has_humans(), "linked": [one["name"] for one in people], "entered": there} | more, headers=HEADERS)
    return every
