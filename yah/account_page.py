"""Le compte d'une personne, pour l'application (site/) : ses assistants, son récapitulatif par e-mail, ses connexions. Les mêmes gestes que la page /compte (host.py),
sur son compte à elle seule ; chacun rend le compte tel qu'il est après lui."""
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from psycopg import DatabaseError

from . import settings
from .commons import assistants as allowing, mailings, signin
from .db import BUSY
from .forms import WRITES, Given, Inside, for_app
from .post import Mailer
from .routes.edit import HEADERS
from .rules import RECENT

API = "/api/compte"
PATHS = {API, *(f"{API}/{one}" for one in ("assistant", "courriel", "sortir-partout"))}


class Assistant(Given):
    client: str
    isOpen: bool


class Mail(Given):
    isOn: bool


def pages(commons_pool: Callable, seated: Callable, inside: Inside, assistants: dict[str, str], mailer: Mailer | None) -> APIRouter:
    router = APIRouter()
    Me = Annotated[signin.Sitting, Depends(for_app(seated))]

    def has_mail(me) -> bool:
        return mailer is not None and me.account in mailer.accounts

    @router.get(API)
    def shown(me: Me) -> JSONResponse:
        """`assistants` : `since` nul, il n'entre pas. `mail` : nul pour un compte sans récapitulatif ; `address` nulle, yah ne l'a pas encore."""
        has_space = inside.of(me.account) is not None
        with commons_pool().connection() as conn:
            allowed = allowing.opened(conn, me.account) if has_space else {}
            mail = (mailings.of(conn, me.account) or {"address": None, "stopped_at": None}) if has_mail(me) else None
        return JSONResponse({"name": me.name, "hasSpace": has_space, "assistantAddress": f"{settings.origin()}/mcp" if has_space else None,
                             "assistants": [{"client": client, "name": name, "since": allowed[client].isoformat() if client in allowed else None} for client, name in assistants.items()] if has_space else [],
                             "mail": mail and {"address": mail["address"], "isOn": mail["stopped_at"] is None}}, headers=HEADERS)

    @router.post(f"{API}/assistant", **WRITES)
    def let_or_shut(given: Assistant, me: Me) -> JSONResponse:
        """Fermer se fait tout de suite ; ouvrir demande d'avoir prouvé qui l'on est il y a peu."""
        if given.client not in assistants:
            raise HTTPException(404, "aucune application de ce nom")
        if given.isOpen and not me.is_fresh:
            raise HTTPException(403, "reconnecte-toi avant d'ouvrir ton compte à un assistant", RECENT)
        with commons_pool().connection() as conn:
            (allowing.let_in if given.isOpen else allowing.shut_out)(conn, me.account, given.client)
        return shown(me)

    @router.post(f"{API}/courriel", **WRITES)
    def stop_or_resume(given: Mail, me: Me) -> JSONResponse:
        if not has_mail(me):
            raise HTTPException(404, "ce compte ne reçoit pas de récapitulatif")
        with commons_pool().connection() as conn, conn.transaction():
            (mailings.resume if given.isOn else mailings.stop)(conn, me.account)
        return shown(me)

    @router.post(f"{API}/sortir-partout", **WRITES)
    def leave(me: Me) -> JSONResponse:
        """Celle-ci comprise. `areDevicesSilent` faux : des appareils reçoivent encore des notifications ; se reconnecter, et recommencer."""
        return JSONResponse({"areDevicesSilent": leave_everywhere(commons_pool(), inside, me.account)}, headers=HEADERS)
    return router


def leave_everywhere(pool, inside: Inside, account: int) -> bool:
    """Ses connexions se ferment quoi qu'il arrive à ses appareils ; chacun de ceux-là se réinscrit à son retour. Rend s'ils sont tous oubliés."""
    are_silent = True
    for found in inside.every(account):
        # L'une en panne n'empêche pas d'effacer ceux de l'autre.
        try:
            with found.app.state.pool.connection() as conn:
                conn.execute("DELETE FROM push_subscriptions")
        except (DatabaseError, *BUSY):
            are_silent = False
    with pool.connection() as conn:
        signin.leave_everywhere(conn, account)
    return are_silent
