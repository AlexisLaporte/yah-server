"""La page d'édition des textes, pour une personne dans son navigateur.

Une personne n'a pas de jeton de machine : l'entrée de l'installation la reconnaît (entry.py). Ses écritures passent par les mêmes règles qu'une
session (version en vigueur, aucun secret), avec « Nom » comme rôle auteur et « navigateur »
comme machine ; elle est manager de tous les groupes (en cours), même d'un
groupe qui n'en a pas encore. L'organigramme et les projets se changent dans routes/manage.py.

Contre les envois forgés depuis une autre page (le cookie de connexion part avec elles), un
POST n'est admis que si son en-tête Origin est celui de yah. Aucune donnée n'entre dans la page
sans être échappée ; la politique de contenu n'admet ni script ni cadre.
"""
import urllib.parse
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import awaiting, history, settings, threads, ui, ui_demands, ui_tasks
from ..auth import Author
from ..documents import LIVE, Text
from ..reservations import BROWSER
from ..rules import Refused
from ..team import team
from ..texts import WRITABLE, resolve, save as save_text

router = APIRouter()
FOUND = 30
HEADERS = {
    # Les seuls scripts sont ceux que yah sert lui-même (static) : ni script
    # en ligne, ni d'ailleurs.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; worker-src 'self'; connect-src 'self'; "
                               "img-src 'self'; manifest-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Frame-Options": "DENY",
    # « no-referrer » ferait envoyer « Origin: null » aux formulaires, que same_origin refuse.
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}


@dataclass(frozen=True)
class Person:
    name: str
    sub: str
    # Ce qui attend un geste d'elle (la pastille de « Pour moi » dans chaque page).
    waiting: int = 0
    # Le service en ligne a une page de compte (host.py) ; une installation à une seule personne n'en a pas.
    has_account: bool = False
    is_fresh: bool = True


def person_of(request: Request) -> Person:
    known = request.app.state.entry.person(request)
    with request.app.state.pool.connection() as conn:
        waiting = awaiting.count(conn)
    return Person(name=known.name, sub=known.sub, waiting=waiting, has_account=request.app.state.has_accounts, is_fresh=known.is_fresh)


def same_origin(origin: str | None = Header(default=None)) -> None:
    if origin != settings.origin():
        raise HTTPException(403, f"envoi refusé : il doit venir d'une page de {settings.origin()}")


def respond(document: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(document, status_code=status, headers=HEADERS)


def text_for(group: str, kind: str, name: str) -> Text:
    if kind not in WRITABLE:
        raise HTTPException(404, f"genre de texte inconnu : {kind}")
    if (kind == "role") != bool(name):
        raise HTTPException(404, "un nom pour une fiche de rôle, aucun pour un texte du groupe")
    return Text(group, kind, name)


def versions_of(conn, text: Text) -> list[dict]:
    return conn.execute(
        "SELECT * FROM documents WHERE group_name = %s AND kind = %s AND name_key = %s ORDER BY version",
        (text.group, text.kind, text.name_key),
    ).fetchall()


@router.get("/edit", response_class=HTMLResponse)
def index(request: Request, q: str = "", person: Person = Depends(person_of)) -> Response:
    if settings.has_screens_end():
        return RedirectResponse("/recherche" + (f"?{urllib.parse.urlencode({'q': q})}" if q else ""), status_code=303, headers=HEADERS)
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            f"""{LIVE} WHERE NOT deleted AND kind = ANY(%s)
                ORDER BY group_name = '_', group_name, kind, name_key""", (list(WRITABLE),)).fetchall()
        colors = {row["name"]: row["color"] for row in conn.execute("SELECT name, color FROM projects WHERE color IS NOT NULL")}
        query = q[:200].strip()
        if not query:
            return respond(ui.index(person, rows, "", colors=colors))
        found = history.still_open(conn, query, FOUND + 1)
        rests = ui_demands.rests([one for group in team(conn)["groups"] for one in group["roles"]])
    tasks = ui_tasks.found(threads.placed(found[:FOUND]), query, len(found) > FOUND, rests)
    return respond(ui.index(person, rows, query, tasks, ui_tasks.STYLE, colors))


def text_view(request: Request, person: Person, text: Text, body: str | None = None, version: int | None = None,
              note: str = "", status: int = 200, shown_version: int | None = None) -> HTMLResponse:
    """Le texte en vigueur dans son formulaire (ou `body` refusé, à reprendre), ou une ancienne
    version en lecture seule (`shown_version`)."""
    with request.app.state.pool.connection() as conn:
        text = resolve(conn, text)
        history = versions_of(conn, text)
    live = history[-1] if history and not history[-1]["deleted"] else None
    if shown_version is not None:
        shown = next((row for row in history if row["version"] == shown_version), None)
        if shown is None:
            raise HTTPException(404, f"pas de version {shown_version} de la {text.label}")
        return respond(ui.text_page(person, text.group, text.kind, text.name, shown, history,
                                    shown["body"] or "", shown["version"], readonly=True))
    current = live["version"] if live else 0
    return respond(ui.text_page(person, text.group, text.kind, text.name, live, history,
                                body if body is not None else (live["body"] if live else ""),
                                version if version is not None else current, note), status)


@router.get("/edit/{group}/{kind}", response_class=HTMLResponse)
def show(group: str, kind: str, request: Request, name: str = "", saved: int = 0, v: int | None = None,
         person: Person = Depends(person_of)) -> HTMLResponse:
    note = ui.note("good", f"Enregistré : version {saved}.") if saved else ""
    return text_view(request, person, text_for(group, kind, name), note=note, shown_version=v)


@router.post("/edit/{group}/{kind}", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def save(group: str, kind: str, request: Request, name: str = "",
               person: Person = Depends(person_of)) -> HTMLResponse:
    text = text_for(group, kind, name)
    fields = urllib.parse.parse_qs((await request.body()).decode(), keep_blank_values=True)
    try:
        body = fields["body"][0].replace("\r\n", "\n")
        version = int(fields["version"][0])
    except (KeyError, IndexError, ValueError):
        raise HTTPException(400, "formulaire incomplet : « body » et « version » attendus")
    author = Author(machine=BROWSER, role=person.name, session=person.sub)
    try:
        row = await run_in_threadpool(save_text, request, text, body, author, version)
    except (HTTPException, Refused) as error:
        detail = error.detail if isinstance(error, HTTPException) else str(error)
        status = error.status_code if isinstance(error, HTTPException) else 422
        if status == 412:
            # Votre texte reste à l'écran, posé sur la version en vigueur : l'enregistrer la remplace,
            # en connaissance de cause (l'historique la garde).
            message = ("Non enregistré : le texte a changé dans yah depuis que vous l'avez ouvert. Votre version est "
                       "ci-dessous ; comparez-la à la dernière (historique), puis enregistrez pour la remplacer.")
            return await run_in_threadpool(text_view, request, person, text, body, None, ui.note("bad", message), 412)
        return await run_in_threadpool(text_view, request, person, text, body, version,
                                       ui.note("bad", f"Non enregistré : {detail}."), status)
    target = ui.link(text.group, text.kind, text.name)
    separator = "&" if "?" in target else "?"
    return RedirectResponse(f"{target}{separator}saved={row['version']}", status_code=303, headers=HEADERS)
