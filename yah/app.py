"""L'application : les routes, la base, les repères en mémoire."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import entry as entries, gestures, grants, preferences, settings
from .bodies import Bodies
from .db import make_pool, pending
from .direct import Direct
from .journal import Journal
from .limits import Tries
from .marks import Marks
from .push import Push
from .recall import Clock
from .routes import (
    actors, batch, boite, delivery, edit, equipe, history, keys, login, manage, mcp, models, preferences as preference_pages, projects, push, reservations, screens, sessions, site, talks,
    tasks, team, texts, threads, todos, tools,
)
from .rules import Refused
from .space import InSpace, Space, enter


def create_app(database_url: str | None = None, entry: entries.Entry | None = None,
               notifier: Push | None = None, space: Space | None = None) -> FastAPI:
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
        pool = make_pool(url)
        try:
            with pool.connection() as conn:
                grants.check_app_role(conn)
                late = pending(conn)
            if late:
                raise RuntimeError(f"migrations en retard : {', '.join(late)} ; lancer « yah migrate » sous le propriétaire")
            with pool.connection() as conn:
                preferences.load(conn)
                gestures.begin(conn)
                gestures.bring_in(conn)
        except BaseException:
            pool.close()
            raise
        app.state.pool = pool
        app.state.marks = Marks(pool)
        app.state.tokens = {}
        app.state.tries = Tries(60, 180, 60.0)
        app.state.entry = entry
        app.state.push = notifier
        app.state.direct = Direct()
        app.state.clock = Clock(pool, app.state.marks, space)
        app.state.clock.start()
        yield
        app.state.clock.stop()
        pool.close()

    # Ni /docs ni /openapi.json : l'API est décrite dans le dépôt, pas à qui frappe à la porte.
    app = FastAPI(title="yah", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(InSpace, space=space)
    app.add_middleware(Bodies)
    # Le dernier ajouté est le premier traversé : il voit toute réponse et sa durée entière.
    app.add_middleware(Journal)

    @app.exception_handler(Refused)
    async def refused(_: Request, error: Refused):
        return JSONResponse(status_code=422, content={"detail": str(error)})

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

    for module in (reservations, keys, batch, actors, projects, texts, sessions, threads, history, delivery, team, login, edit, boite, equipe, tasks, todos,
                   manage, preference_pages, push, screens, talks, site, models, tools, mcp):
        app.include_router(module.router)
    return app
