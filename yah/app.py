"""L'application : les routes, la base, les repères en mémoire."""
import os
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import entry as entries, gestures, grants, preferences, settings, teams
from .bodies import Bodies
from .db import BUSY, Hold, make_pool, pending
from .direct import Direct
from .journal import Journal
from .limits import Tries
from .lost import say_lost
from .marks import Marks
from .push import Push
from .recall import Clock, leave
from .routes import (
    account_api, actors, agent_api, batch, boite, closings, delivery, edit, equipe, group_api, history, keys, login, manage, mcp, models, openings, preferences as preference_pages, projects, push, reservations, screens, sessions, site, talks,
    task_api, tasks, team, texts, threads, todos, tools,
)
from .rules import Refused
from .space import InSpace, Space, enter


def say_busy(app: FastAPI) -> None:
    async def busy(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"detail": "yah est occupé : réessayer"}, 503, {"Retry-After": "2"})
    for one in BUSY:
        app.add_exception_handler(one, busy)


def create_app(database_url: str | None = None, entry: entries.Entry | None = None,
               notifier: Push | None = None, space: Space | None = None, is_alone: bool = True,
               leave: Callable[[], None] = leave, propose: Callable[..., str] | None = None,
               share: Callable[[Callable], str] | None = None, invited: Callable | None = None, outside: Callable[[list[str]], list[str]] = lambda roles: [], has_accounts: bool = False) -> FastAPI:
    """`is_alone` : refuse de démarrer si un autre service tient la même base. `leave` : ce que fait l'horloge si un autre la prend ensuite.
    `propose` : préparer une demande à une autre personne (tools/send.py) ; absent, il n'y en a pas d'autre ici.
    `share` : agir dans les projets partagés (tools/project.py) ; absent de même. `invited` : les invitations d'un groupe (entry_page.waiting_of) ; de même.
    `outside` : où d'autres personnes connaissent déjà un de ces rôles (between.outside_of) ; nulle part, sans elles. `has_accounts` : la personne a une page de compte (host.py)."""
    settings.check()
    space = space or Space()
    url = database_url or os.environ.get("YAH_DATABASE_URL")
    if not url:
        raise RuntimeError("YAH_DATABASE_URL manque")
    entry = entry or entries.from_env()
    notifier = notifier or Push.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        enter(space)
        held = Hold(url) if is_alone else None
        pool = make_pool(url)
        try:
            with pool.connection() as conn:
                grants.check_app_role(conn)
                late = pending(conn)
            if late:
                raise RuntimeError(f"migrations en retard : {', '.join(late)} ; lancer « yah migrate » sous le propriétaire")
            with pool.connection() as conn:
                space.id = str(conn.execute("SELECT id FROM identity").fetchone()["id"])
                preferences.load(conn)
                gestures.begin(conn)
                gestures.bring_in(conn)
                teams.fill(conn)
        except BaseException:
            pool.close()
            if held:
                held.close()
            raise
        app.state.pool = pool
        app.state.marks = Marks(pool)
        app.state.tokens = {}
        app.state.tries = Tries(60, 180, 60.0)
        app.state.entry = entry
        app.state.push = notifier
        app.state.direct = Direct()
        app.state.propose, app.state.share, app.state.invited, app.state.outside = propose, share, invited, outside
        app.state.has_accounts = has_accounts
        app.state.clock = Clock(pool, app.state.marks, space, held.is_kept if held else lambda: True, leave)
        app.state.clock.start()
        yield
        app.state.clock.stop()
        pool.close()
        if held:
            held.close()

    # Ni /docs ni /openapi.json : l'API est décrite dans le dépôt, pas à qui frappe à la porte.
    app = FastAPI(title="yah", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(InSpace, space=space)
    app.add_middleware(Bodies)
    # Le dernier ajouté est le premier traversé : il voit toute réponse et sa durée entière.
    app.add_middleware(Journal)

    @app.exception_handler(Refused)
    async def refused(_: Request, error: Refused):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    say_busy(app)

    say_lost(app)

    @app.get("/health")
    def health(request: Request):
        """Ouverte (sonde Uptime Kuma, livraison) : la base répond, et le rôle du service a
        exactement les droits de grants.py, ni plus ni moins."""
        with request.app.state.pool.connection() as conn:
            role = conn.execute("SELECT current_user AS role").fetchone()["role"]
            missing, extra = grants.check(conn, role)
        rights = not missing and not extra
        body = {"status": "ok" if rights else "error", "checks": {"base": {"ok": True}, "droits": {"ok": rights}}}
        return JSONResponse(status_code=200 if rights else 503, content=body)

    for module in (reservations, keys, batch, actors, account_api, agent_api, group_api, projects, texts, sessions, openings, closings, threads, history, delivery, team, login, edit, boite, equipe, tasks, task_api, todos,
                   manage, preference_pages, push, screens, talks, site, models, tools, mcp):
        app.include_router(module.router)
    return app
