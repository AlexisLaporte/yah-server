"""Gérer les projets et les rôles dans le navigateur de la personne : la page d'un projet et celle d'un rôle, créer, déplacer, archiver, rouvrir.

Mêmes règles que /edit : l'entrée reconnaît la personne, un POST n'est admis que de l'origine de
yah, rien n'entre dans la page sans être échappé. Chaque écriture passe par les règles communes (actors.py,
projects.py) sur la version que la page a montrée, signée du nom de la personne depuis le « navigateur » :
elle vaut donc aussi pour un groupe réservé à une machine, comme ses textes.
"""
import urllib.parse
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from .. import actors, archiving, changes, gestures, projects, threads, ui, ui_manage, ui_tasks
from ..auth import Author
from ..documents import Text
from ..reservations import BROWSER
from ..rules import PERSON, TRANSVERSE, Refused, key
from ..team import halted, team
from .boite import back, detail
from .edit import Person, person_of, respond, same_origin

router = APIRouter()
CLOSED_SHOWN, CLOSED_DAYS = 15, 7
DONE = {"projet": "Projet créé.", "role": "Rôle créé.", "dossier": "Dossier de travail enregistré.",
        "place": "Rattachement enregistré.", "rouvert": "Rouvert.", "archive": "Archivé : rien n'est supprimé."}


def done(code: str) -> str:
    return ui.note("good", DONE[code]) if code in DONE else ""


def signed(person: Person) -> Author:
    return Author(machine=BROWSER, role=person.name, session=person.sub)


def speaking(person: Person) -> gestures.Speaker:
    return gestures.Speaker(PERSON, "page", None, person.sub)


async def fields_of(request: Request) -> dict[str, list[str]]:
    return urllib.parse.parse_qs((await request.body()).decode(), keep_blank_values=True)


def first(fields: dict[str, list[str]], name: str) -> str:
    return fields.get(name, [""])[0].strip()


def version_in(fields: dict[str, list[str]]) -> int:
    if not first(fields, "version").isdigit():
        raise HTTPException(400, "formulaire incomplet : « version » attendue")
    return int(first(fields, "version"))


async def attempt(request: Request, write: Callable, again: Callable[[str, int], HTMLResponse], target: str):
    """Écrit dans une transaction, puis mène à `target` ; refusée, remontre la page avec la raison."""
    def work() -> None:
        with request.app.state.pool.connection() as conn, conn.transaction():
            write(conn)
        request.app.state.marks.advance("documents", "actors", "projects", "threads")
    try:
        await run_in_threadpool(work)
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(again, ui.note("bad", f"Rien n'est changé : {text}."), status)
    return back(target)


# ---------- Un projet ----------

def demands_of(conn, group: str, chart, home: str | None, roles: list[dict], case: str) -> str:
    """Les demandes du projet : tout ce que ses rôles portent ou attendent d'ailleurs, et les dernières closes ; `case` :
    la liste choisie dans la matrice."""
    members = [row for row, _ in chart.in_order(home)]
    keys = [row["name_key"] for row in members]
    rows = threads.select(conn, "t.status = 'ouverte' AND (t.assignee_key = ANY(%s) OR t.author_key = ANY(%s))", (keys, keys), "t.id")
    closed = threads.closures(conn, keys, CLOSED_SHOWN + 1, CLOSED_DAYS)
    return ui_tasks.of_project(group, [row["name"] for row in members], threads.placed(rows), closed[:CLOSED_SHOWN],
                               len(closed) > CLOSED_SHOWN, halted(roles), case)


def project_view(request: Request, person: Person, group: str, note: str = "", status: int = 200, case: str = "") -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        home = None if group == TRANSVERSE else group
        project = projects.project_of(conn, group) if home else None
        if project and project["status"] == "archived":
            return respond(ui_manage.archived_project(person, project, archiving.archived_roles(conn, group), note), status)
        chart = actors.chart(conn)
        found = next((one["roles"] for one in team(conn)["groups"] if one["group"] == group), [])
        texts = {kind: Text(group, kind).live(conn) for kind in ("brief", "chantier")} if home else {}
        return respond(ui_manage.project(person, group, project, chart, found, texts, changes.of_project(conn, home),
                                         threads.for_person(conn), demands_of(conn, group, chart, home, found, case), note),
                       status)


@router.get("/projet/{group}", response_class=HTMLResponse)
def show_project(group: str, request: Request, ok: str = "", case: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    return project_view(request, person, group, done(ok), case=case)


@router.get("/projets/nouveau", response_class=HTMLResponse)
def ask_project(person: Person = Depends(person_of)) -> HTMLResponse:
    return respond(ui_manage.new_project(person))


@router.post("/projets/nouveau", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def create_project(request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    name, folder = first(fields, "name"), first(fields, "folder")
    return await attempt(
        request, lambda conn: projects.write(conn, name, "active", folder or None, signed(person), 0),
        lambda note, status: respond(ui_manage.new_project(person, name, folder, note), status), f"{ui.project_link(name)}?ok=projet")


@router.post("/projet/{group}/dossier", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def change_folder(group: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    version = version_in(fields)
    return await attempt(
        request, lambda conn: projects.write(conn, group, projects.project_of(conn, group)["status"],
                                             first(fields, "folder") or None, signed(person), version),
        lambda note, status: project_view(request, person, group, note, status), f"{ui.project_link(group)}?ok=dossier")


def archive_view(request: Request, person: Person, group: str, note: str = "", status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        return respond(ui_manage.archive_project(person, archiving.plan(conn, group), note), status)


@router.get("/projet/{group}/archiver", response_class=HTMLResponse)
def ask_archive(group: str, request: Request, person: Person = Depends(person_of)) -> HTMLResponse:
    return archive_view(request, person, group)


@router.post("/projet/{group}/archiver", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def archive_project(group: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    return await attempt(
        request, lambda conn: archiving.archive(conn, group, first(fields, "stamp"), signed(person), speaking(person)),
        lambda note, status: archive_view(request, person, group, note, status), "/archives?ok=archive")


@router.post("/projet/{group}/rouvrir", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def reopen_project(group: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    version = version_in(fields)
    return await attempt(
        request, lambda conn: archiving.reopen(conn, group, version, set(fields.get("role", [])), signed(person)),
        lambda note, status: project_view(request, person, group, note, status), f"{ui.project_link(group)}?ok=rouvert")


@router.get("/archives", response_class=HTMLResponse)
def archives(request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            """SELECT p.*, (SELECT count(*) FROM actors a WHERE a.group_name = p.name) AS roles
               FROM projects p ORDER BY p.at DESC, p.name""").fetchall()
        roles = conn.execute(
            """SELECT a.* FROM actors a LEFT JOIN projects p ON p.name = a.group_name
               WHERE a.kind = 'role' AND a.status = 'archived' AND p.status IS DISTINCT FROM 'archived'
               ORDER BY a.at DESC, a.name_key""").fetchall()
    return respond(ui_manage.archives(person, rows, roles, done(ok)))


# ---------- Un rôle ----------

def new_role_view(request: Request, person: Person, group: str, name: str = "", manager: str = "", note: str = "",
                  status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        if group != TRANSVERSE:
            projects.project_of(conn, group)
        return respond(ui_manage.new_role(person, group, actors.chart(conn), name, manager, note), status)


@router.get("/projet/{group}/role", response_class=HTMLResponse)
def ask_role(group: str, request: Request, person: Person = Depends(person_of)) -> HTMLResponse:
    return new_role_view(request, person, group)


@router.post("/projet/{group}/role", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def create_role(group: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    name, manager = first(fields, "name"), first(fields, "manager")
    wish = actors.Wish(None if group == TRANSVERSE else group, manager or None, "active")
    return await attempt(
        request, lambda conn: actors.write(conn, name, wish, signed(person), 0),
        lambda note, status: new_role_view(request, person, group, name, manager, note, status),
        f"{ui.role_link(name)}?ok=role")


def role_view(request: Request, person: Person, name: str, note: str = "", status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        row = actors.role_of(conn, name)
        chart = actors.chart(conn)
        found = next((one for group in team(conn)["groups"] for one in group["roles"] if key(one["role"]) == row["name_key"]),
                     None) if row["status"] == "active" else None
        groups = [one["name"] for one in conn.execute(
            "SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()]
        return respond(ui_manage.role(person, row, chart, found, actors.card_of(conn, row),
                                      threads.views(conn, row["name_key"]), threads.closures(conn, [row["name_key"]], CLOSED_SHOWN),
                                      groups, note), status)


@router.get("/role/{name}", response_class=HTMLResponse)
def show_role(name: str, request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    return role_view(request, person, name, done(ok))


@router.post("/role/{name}", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def place_role(name: str, request: Request, person: Person = Depends(person_of)):
    """Son projet et son manager ; un rôle archivé est rouvert du même geste."""
    fields = await fields_of(request)
    version, group, manager = version_in(fields), first(fields, "group"), first(fields, "manager")
    if not group:
        return await run_in_threadpool(role_view, request, person, name, ui.note("bad", "Rien n'est changé : choisis un projet."), 422)
    wish = actors.Wish(None if group == TRANSVERSE else group, manager or None, "active")

    def write(conn) -> None:
        actors.role_of(conn, name)
        actors.write(conn, name, wish, signed(person), version)
    return await attempt(request, write, lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok={'rouvert' if first(fields, 'reopen') else 'place'}")


@router.post("/role/{name}/archiver", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def archive_role(name: str, request: Request, person: Person = Depends(person_of)):
    version = version_in(await fields_of(request))

    def write(conn) -> None:
        row = actors.role_of(conn, name)
        actors.write(conn, name, actors.Wish(row["group_name"], row["manager_name"], "archived"), signed(person), version)
        gestures.give_back(conn, speaking(person), [row["name_key"]], "rôle archivé")
    return await attempt(request, write, lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok=archive")
