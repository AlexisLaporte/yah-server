"""Se connecter et se déconnecter, quand l'entrée est un mot de passe (entry.py) ; sinon ces pages n'existent pas."""
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import ui
from ..entry import SESSION_S, ByPassword
from ..ui_login import login_page
from .edit import HEADERS, respond, same_origin

router = APIRouter()
HOME = "/a-faire"


def by_password(request: Request) -> ByPassword:
    if not isinstance(request.app.state.entry, ByPassword):
        raise HTTPException(404, "Not Found")
    return request.app.state.entry


def local(target: str) -> str:
    """Une page de yah, jamais une autre adresse (« //ailleurs », « /\\ailleurs »)."""
    return target if target.startswith("/") and target[1:2] not in ("/", "\\") and target.isprintable() else HOME


def new_login(request: Request, entry: ByPassword) -> str:
    with request.app.state.pool.connection() as conn:
        return entry.open_login(conn)


@router.get("/entrer", response_class=HTMLResponse)
def show(vers: str = HOME, _: ByPassword = Depends(by_password)) -> HTMLResponse:
    return respond(login_page(local(vers)))


@router.post("/entrer", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def enter(request: Request, entry: ByPassword = Depends(by_password)):
    fields = urllib.parse.parse_qs((await request.body()).decode(errors="replace"), keep_blank_values=True)
    target = local(fields.get("vers", [HOME])[0])
    try:
        # L'empreinte est lente exprès : hors de la boucle, qui sert toutes les machines.
        opened = await run_in_threadpool(entry.try_password, fields.get("password", [""])[0],
                                         request.client.host if request.client else "")
    except HTTPException as error:
        return respond(login_page(target, ui.note("bad", f"{str(error.detail).capitalize()}.")), error.status_code)
    if not opened:
        return respond(login_page(target, ui.note("bad", "Mot de passe refusé.")), 401)
    answer = RedirectResponse(target, status_code=303, headers=HEADERS)
    answer.set_cookie(entry.cookie, await run_in_threadpool(new_login, request, entry), max_age=SESSION_S, path="/", secure=entry.secure,
                      httponly=True, samesite="lax")
    return answer


@router.post("/sortir", dependencies=[Depends(same_origin)])
def leave(request: Request, entry: ByPassword = Depends(by_password)) -> RedirectResponse:
    token = request.cookies.get(entry.cookie)
    if token:
        with request.app.state.pool.connection() as conn:
            entry.close_login(conn, token)
    answer = RedirectResponse("/entrer", status_code=303, headers=HEADERS)
    answer.delete_cookie(entry.cookie, path="/", secure=entry.secure, httponly=True, samesite="lax")
    return answer
