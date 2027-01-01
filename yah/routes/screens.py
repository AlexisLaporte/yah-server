"""L'écran et la conversation d'une session en direct (yah/direct.py) : la connexion du programme de sa machine, et le flux de la page.
Aucune route ne les rend à une machine : seule la page de la personne les montre."""
import asyncio
import contextlib

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError

from ..auth import bearer_of
from ..direct import Kind, Refused, Screen, Talk, Unsaid
from .edit import person_of
from .sessions import snapshots
from .site import Reader

router = APIRouter()
SENT = TypeAdapter(Screen | Refused | Talk | Unsaid)
# Un écran de 500 lignes tient dans cette taille ; au-delà, ce n'est pas un écran.
MOST = 2 * 1024 * 1024
# Un jeton révoqué ferme la connexion dans ce délai.
CHECK_S = 20.0
# Chaque heure, la machine se reconnecte et repasse par l'entrée de yah.
LIFE_S = 3600.0
# La machine oublie une liste au bout de 60 s : yah la répète, sinon elle cesse d'envoyer.
REPEAT_S = 20.0
DENIED, UNREADABLE, REPLACED, AGAIN = 4403, 4400, 4409, 4408


async def is_known(socket: WebSocket, machine: str) -> bool:
    """Ce jeton est-il celui de cette machine ?"""
    try:
        name, role_key = await run_in_threadpool(bearer_of, socket, socket.headers.get("authorization", ""), None)
        if not await run_in_threadpool(socket.app.state.entry.still, socket):
            return False
    except HTTPException:
        return False
    return name == machine and role_key is None


@router.websocket("/machines/{machine}/screens/live")
async def link(machine: str, socket: WebSocket, talks: bool = False) -> None:
    """yah dit quelles sessions sont regardées, la machine envoie leurs écrans, et leurs conversations si elle le sait (`talks`). Un navigateur dit toujours son
    origine : aucun n'entre ici."""
    try:
        await run_in_threadpool(socket.app.state.entry.admit, socket)
    except HTTPException:
        return await socket.close(DENIED)
    if "origin" in socket.headers or not await is_known(socket, machine):
        return await socket.close(DENIED)
    await socket.accept()
    direct = socket.app.state.direct
    mine = direct.join(machine, talks)

    async def tell() -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(mine.changed.wait(), REPEAT_S)
            mine.changed.clear()
            await socket.send_json({"watch": direct.watched(machine)} | ({"talks": direct.watched(machine, "talk")} if talks else {}))

    async def take() -> int:
        while True:
            text = await socket.receive_text()
            if len(text) > MOST:
                return UNREADABLE
            try:
                given = SENT.validate_json(text)
            except ValidationError:
                return UNREADABLE
            direct.take(machine, await run_in_threadpool(given.cleaned) if isinstance(given, Talk) else given)

    async def check() -> int:
        while True:
            await asyncio.sleep(CHECK_S)
            if not await is_known(socket, machine):
                return DENIED

    async def give_way() -> int:
        await mine.replaced.wait()
        return REPLACED

    async def renew() -> int:
        await asyncio.sleep(LIFE_S)
        return AGAIN

    works = [asyncio.create_task(one()) for one in (take, tell, check, give_way, renew)]
    try:
        done, _ = await asyncio.wait(works, return_when=asyncio.FIRST_COMPLETED)
        ended = done.pop()
        if not ended.exception():
            await socket.close(ended.result())
        elif not isinstance(ended.exception(), WebSocketDisconnect):
            raise ended.exception()
    finally:
        direct.leave(machine, mine)
        for one in works:
            one.cancel()
        await asyncio.gather(*works, return_exceptions=True)


def machine_showing(request: Request, sid: str) -> str:
    with request.app.state.pool.connection() as conn:
        found = next((machine["machine"] for machine in snapshots(conn) for one in machine["sessions"]
                      if one["sid"] == sid and one["open"]), None)
    if found is None:
        raise HTTPException(404, "cette session n'est pas ouverte")
    return found


@router.get("/api/sessions/{sid}/screen", response_class=StreamingResponse)
async def show_screen(sid: str, request: Request, person: Reader) -> StreamingResponse:
    return await show(sid, request, "screen")


@router.get("/api/sessions/{sid}/talk", response_class=StreamingResponse)
async def show_talk(sid: str, request: Request, person: Reader) -> StreamingResponse:
    return await show(sid, request, "talk")


async def show(sid: str, request: Request, kind: Kind) -> StreamingResponse:
    """Ouvrir ce flux dit à la machine qu'on regarde cette session ; le fermer l'arrête."""
    machine = await run_in_threadpool(machine_showing, request, sid)

    def is_still() -> bool:
        try:
            person_of(request)
            return machine_showing(request, sid) == machine
        except HTTPException:
            return False
    return StreamingResponse(request.app.state.direct.watch(machine, sid, lambda: run_in_threadpool(is_still), kind=kind),
                             media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
