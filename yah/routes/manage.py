"""Gérer les projets et les rôles dans le navigateur de la personne : la page d'un projet et celle d'un rôle, créer, déplacer, archiver, rouvrir.

Mêmes règles que /edit : l'entrée reconnaît la personne, un POST n'est admis que de l'origine de
yah, rien n'entre dans la page sans être échappé. Chaque écriture passe par les règles communes (actors.py,
projects.py) sur la version que la page a montrée, signée du nom de la personne depuis le « navigateur » :
elle vaut donc aussi pour un groupe réservé à une machine, comme ses textes.
"""
import urllib.parse
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from .. import actors, agents, archiving, awaiting, changes, gestures, humans, members, names, projects, settings, site, threads, ui, ui_demands, ui_manage, ui_tasks
from ..auth import Author
from ..documents import Text
from ..reservations import BROWSER
from ..rules import PERSON, TRANSVERSE, Refused, key
from ..team import team
from .boite import back, detail
from .edit import Person, person_of, respond, same_origin
from .shell import shell

router = APIRouter()
CLOSED_SHOWN, CLOSED_DAYS = 15, 7
SUBJECT = 120
DONE = {"projet": "Groupe créé.", "role": "Agent créé.", "dossier": "Dossier de travail enregistré.",
        "place": "Rattachement enregistré.", "rouvert": "Rouvert.", "archive": "Archivé : rien n'est supprimé.",
        "equipe": "Placé sous cet agent.",
        "chef": "Équipe mise à jour.",
        "tache": "Tâche donnée : son agent l'a en « maintenant ».",
        "donnee": "Tâche donnée.",
        "couleur": "Couleur enregistrée.",
        "nom": "Renommé. L'ancien nom mène toujours à cet agent.",
        "nom-long": "Nom long enregistré."}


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
        request.app.state.marks.advance("documents", "actors", "projects", "threads", "sessions")
    try:
        await run_in_threadpool(work)
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(again, ui.note("bad", f"Rien n'est changé : {text}."), status)
    return back(target)


# ---------- Un projet ----------

def people_of(conn, group: str | None) -> list[str]:
    """Les personnes à qui une tâche de ce groupe se donne : elle, et celles qu'elle y a fait entrer. Vide tant que ces accès sont éteints."""
    return [PERSON, *members.workers_in(conn, group)] if group and settings.has_humans() else []


def guests_of(request: Request, conn, group: str | None) -> list[dict] | None:
    """Ses personnes entrées ou invitées, avec de quoi en inviter ; rien là où l'on n'invite pas par un lien."""
    read = request.app.state.invited
    found = read(group) if read and group else None
    if found is None:
        return None
    waiting, devices = found
    return [*({"id": one["account"], "name": one["name"], "state": "entree", "place": one["place"], "at": one["added_at"], "device": devices.get(one["account"])} for one in members.arrivals(conn, group)),
            *({"id": one["id"], "address": one["address"], "state": "invitee", "until": one["expires_at"]} for one in waiting)]


def demands_of(conn, group: str, chart, home: str | None, roles: list[dict], people: list[str]) -> str:
    """Les demandes du groupe : tout ce que ses rôles portent ou attendent d'ailleurs, ce que ses personnes y portent, et les dernières closes."""
    crew = [row for row, _ in chart.in_order(home)]
    keys = [row["name_key"] for row in crew]
    here = home if people else None
    rows = threads.select(conn, "t.status = 'ouverte' AND (t.assignee_key = ANY(%s) OR t.author_key = ANY(%s) OR t.kind = 'demande' AND t.human_group = %s OR t.partner_key = ANY(%s))", (keys, keys, here, keys if people else []), "t.id")
    closed = threads.closures(conn, keys, CLOSED_SHOWN + 1, CLOSED_DAYS)
    if people:
        closed = sorted([*closed, *closed_by_people(conn, group, {one["id"] for one in closed})], key=lambda one: one["closedAt"], reverse=True)[:CLOSED_SHOWN + 1]
    return ui_tasks.of_project(group, [row["name"] for row in crew], threads.placed(rows), closed[:CLOSED_SHOWN],
                               len(closed) > CLOSED_SHOWN, ui_demands.rests(roles), {one["now"]["id"] for one in roles if one["now"]}, awaiting.stopped(conn, roles), people)


def closed_by_people(conn, group: str, known: set[int]) -> list[dict]:
    """Ce que des personnes ont clos dans ce groupe, hors de ce qui est déjà connu."""
    rows = threads.select(conn, "t.kind = 'demande' AND t.human_group = %s AND t.closed_at > now() - make_interval(days => %s) AND NOT t.id = ANY(%s)",
                          (group, CLOSED_DAYS, list(known)), "t.closed_at DESC, t.id DESC", CLOSED_SHOWN + 1)
    said = threads.results(conn, [row["id"] for row in rows])
    return [{**threads.header(row), "result": said.get(row["id"])} for row in rows]


def project_view(request: Request, person: Person, group: str, note: str = "", status: int = 200, shown: str = "taches", draft: str = "", chosen: str = "", human: str = "") -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        home = None if group == TRANSVERSE else group
        project = projects.project_of(conn, group) if home else None
        if project and project["status"] == "archived":
            return respond(ui_manage.archived_project(person, project, archiving.archived_roles(conn, group), note), status)
        chart = actors.chart(conn)
        found = site.with_doors(conn, next((one["roles"] for one in team(conn)["groups"] if one["group"] == group), []))
        texts = {kind: Text(group, kind).live(conn) for kind in ("brief", "chantier")} if home else {}
        people = people_of(conn, home)
        return respond(ui_manage.project(person, group, project, chart, found, texts, changes.of_project(conn, home),
                                         threads.for_person(conn), demands_of(conn, group, chart, home, found, people), note, shown, draft, chosen, people, human, guests_of(request, conn, home)),
                       status)


@router.get("/projet/{group}", response_class=HTMLResponse)
def show_project(group: str, request: Request, ok: str = "", voir: str = "taches", person: Person = Depends(person_of)) -> Response:
    # Les rôles transverses ne sont pas un groupe : l'application ne les montre pas là.
    if settings.has_screens() and group != TRANSVERSE:
        return back(f"/groupe/{urllib.parse.quote(group, safe='')}")
    return project_view(request, person, group, done(ok), shown=voir if voir in ui_manage.TABS else "taches")


@router.post("/projet/{group}/tache", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def add_task(group: str, request: Request, person: Person = Depends(person_of)):
    """Une tâche qu'elle donne à un agent de ce groupe ; à une de ses personnes, ou aux deux, quand elles y entrent."""
    fields = await fields_of(request)
    text, name = first(fields, "text").replace("\r\n", "\n").strip(), first(fields, "role")
    human = first(fields, "human") if settings.has_humans() else ""

    def write(conn) -> None:
        if not text:
            raise Refused("dis ce qu'il faut faire")
        if human:
            humans.hand(conn, speaking(person), group, human, subject_of(text), text, agent=name or None)
            return
        if settings.has_humans() and not name:
            raise Refused("choisis une personne, un agent, ou les deux")
        role = actors.role_of(conn, name)
        if (role["group_name"] or TRANSVERSE) != group:
            raise Refused(f"« {name} » n'est pas dans ce groupe")
        gestures.begin(conn)
        gestures.open_thread(conn, speaking(person), gestures.Opening("demande", subject_of(text), text, actor=role["name"]))
    return await attempt(request, write, lambda note, status: project_view(request, person, group, note, status, draft=text, chosen=name, human=human),
                         f"{ui.project_link(group)}?ok={'donnee' if human else 'tache'}")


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
        lambda note, status: project_view(request, person, group, note, status, "but"), f"{ui.project_link(group)}?ok=dossier&voir=but")


@router.post("/projet/{group}/couleur", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def paint(group: str, request: Request, person: Person = Depends(person_of)):
    color = first(await fields_of(request), "color") or None
    return await attempt(request, lambda conn: projects.paint(conn, group, color, signed(person)),
                         lambda note, status: project_view(request, person, group, note, status, "but"), f"{ui.project_link(group)}?ok=couleur&voir=but")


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
    if settings.has_screens_suite():
        return respond(shell())
    with request.app.state.pool.connection() as conn:
        rows, roles = archiving.groups(conn), archiving.agents(conn)
        active = conn.execute("SELECT count(*) AS n FROM projects WHERE status = 'active'").fetchone()["n"]
    return respond(ui_manage.archives(person, active, rows, roles, done(ok)))


# ---------- Un rôle ----------

def new_role_view(request: Request, person: Person, group: str, name: str = "", team: str = "", note: str = "", status: int = 200, under: str = "") -> HTMLResponse:
    """`under` : le rôle sous qui le créer, même s'il ne dirige encore personne."""
    with request.app.state.pool.connection() as conn:
        if group != TRANSVERSE:
            projects.project_of(conn, group)
        return respond(ui_manage.new_role(person, group, actors.chart(conn), name, team, note, under), status)


@router.get("/projet/{group}/role", response_class=HTMLResponse)
def ask_role(group: str, request: Request, sous: str = "", person: Person = Depends(person_of)) -> Response:
    if settings.has_screens_suite() and group != TRANSVERSE:
        under = f"?sous={urllib.parse.quote(sous, safe='')}" if sous else ""
        return back(f"/groupe/{urllib.parse.quote(group, safe='')}/agent{under}")
    return new_role_view(request, person, group, under=sous)


@router.post("/projet/{group}/role", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def create_role(group: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    name, team, under = first(fields, "name"), first(fields, "team"), first(fields, "under")
    return await attempt(
        request, lambda conn: agents.create(conn, signed(person), name, group, team, under),
        lambda note, status: new_role_view(request, person, group, name, team, note, status, under),
        f"{ui.role_link(name)}?ok=role")


def role_view(request: Request, person: Person, name: str, note: str = "", status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        row = actors.role_of(conn, name)
        chart = actors.chart(conn)
        found = next((one for group in team(conn)["groups"] for one in group["roles"] if key(one["role"]) == key(row["name"])),
                     None) if row["status"] == "active" else None
        if found:
            found, = site.with_doors(conn, [found])
        groups = [one["name"] for one in conn.execute(
            "SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()]
        return respond(ui_manage.role(person, row, chart, found, actors.card_of(conn, row),
                                      threads.views(conn, row["name_key"]), threads.closures(conn, [row["name_key"]], CLOSED_SHOWN),
                                      groups, names.citing(conn, row), note), status)


@router.get("/role/{name}", response_class=HTMLResponse)
def show_role(name: str, request: Request, ok: str = "", person: Person = Depends(person_of)) -> Response:
    if settings.has_screens_suite():
        return back(f"/equipe/{urllib.parse.quote(name, safe='')}/fiche")
    return role_view(request, person, name, done(ok))


@router.post("/role/{name}", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def place_role(name: str, request: Request, person: Person = Depends(person_of)):
    """Son projet, son équipe et celle où il intervient ; un rôle archivé est rouvert du même geste."""
    fields = await fields_of(request)
    version, group, team, helps = version_in(fields), first(fields, "group"), first(fields, "team"), first(fields, "helps")
    if not group:
        return await run_in_threadpool(role_view, request, person, name, ui.note("bad", "Rien n'est changé : choisis un groupe."), 422)
    return await attempt(request, lambda conn: agents.place(conn, signed(person), name, group, team, helps, version), lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok={'rouvert' if first(fields, 'reopen') else 'place'}")


@router.post("/role/{name}/equipe", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def lead_role(name: str, request: Request, person: Person = Depends(person_of)):
    """Place un rôle sous celui-ci, sans changer son projet."""
    member = first(await fields_of(request), "member")

    def write(conn) -> None:
        boss, row = actors.role_of(conn, name), actors.role_of(conn, member)
        if row["status"] != "active":
            raise HTTPException(409, f"« {row['name']} » est archivé : rouvre-le d'abord.")
        actors.write(conn, row["name"], actors.Wish(row["group_name"], boss["name"], "active"), signed(person), row["version"])
    return await attempt(request, write, lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok=equipe")


@router.post("/role/{name}/chef", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def change_team(name: str, request: Request, person: Person = Depends(person_of)):
    """L'équipe de ce chef : son nom, et qui la dirige."""
    fields = await fields_of(request)
    wanted, lead = first(fields, "called"), first(fields, "lead")

    return await attempt(request, lambda conn: agents.change_team(conn, signed(person), name, wanted, lead), lambda note, status: role_view(request, person, name, note, status), f"{ui.role_link(lead or name)}?ok=chef")


def subject_of(text: str) -> str:
    """Le sujet d'une tâche que la personne donne en écrivant : sa première ligne, coupée à un mot."""
    line = "".join(one if one.isprintable() else " " for one in text.strip().split("\n", 1)[0]).strip()
    return line if len(line) <= SUBJECT else f"{line[:SUBJECT - 1].rsplit(' ', 1)[0]}…"


@router.post("/role/{name}/nom", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def rename_role(name: str, request: Request, person: Person = Depends(person_of)):
    fields = await fields_of(request)
    version, wanted = version_in(fields), first(fields, "name")
    if not wanted:
        return await run_in_threadpool(role_view, request, person, name, ui.note("bad", "Rien n'est changé : écris un nom."), 422)

    return await attempt(request, lambda conn: agents.rename(conn, signed(person), name, wanted, version), lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(wanted)}?ok=nom")


@router.post("/role/{name}/nom-long", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def entitle_role(name: str, request: Request, person: Person = Depends(person_of)):
    """Son nom long, pour l'affichage ; vide, il n'en a plus."""
    fields = await fields_of(request)
    if "long_name" not in fields:
        raise HTTPException(400, "formulaire incomplet : « long_name » attendu")

    return await attempt(request, lambda conn: agents.entitle(conn, name, first(fields, "long_name")), lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok=nom-long")


@router.post("/role/{name}/archiver", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def archive_role(name: str, request: Request, person: Person = Depends(person_of)):
    version = version_in(await fields_of(request))

    return await attempt(request, lambda conn: agents.archive(conn, signed(person), speaking(person), name, version), lambda note, status: role_view(request, person, name, note, status),
                         f"{ui.role_link(name)}?ok=archive")
