"""L'application : les routes, la base, les repères en mémoire."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import entry as entries, grants, settings
from .bodies import Bodies
from .db import make_pool, pending
from .marks import Marks
from .push import Push
from .recall import Clock
from .routes import (
    actors, batch, boite, delivery, edit, equipe, history, login, manage, mcp, models, projects, push, reservations, screens, sessions, tasks,
    team, texts, threads, tools,
)
from .rules import Refused
from .screens import Screens


def create_app(database_url: str | None = None, entry: entries.Entry | None = None,
               notifier: Push | None = None) -> FastAPI:
    settings.check()
    url = database_url or os.environ.get("YAH_DATABASE_URL")
    if not url:
        raise RuntimeError("YAH_DATABASE_URL manque")
    entry = entry or entries.from_env()
    notifier = notifier or Push.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = make_pool(url)
        try:
            with pool.connection() as conn:
                grants.check_app_role(conn)
                late = pending(conn)
            if late:
                raise RuntimeError(f"migrations en retard : {', '.join(late)} ; lancer « yah migrate » sous le propriétaire")
        except BaseException:
            pool.close()
            raise
        app.state.pool = pool
        app.state.marks = Marks(pool)
        app.state.tokens = {}
        app.state.entry = entry
        app.state.push = notifier
        app.state.screens = Screens()
        app.state.clock = Clock(pool, app.state.marks)
        app.state.clock.start()
        yield
        app.state.clock.stop()
        pool.close()

    # Ni /docs ni /openapi.json : l'API est décrite dans le dépôt, pas à qui frappe à la porte.
    app = FastAPI(title="yah", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Bodies)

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

    for module in (reservations, batch, actors, projects, texts, sessions, threads, history, delivery, team, login, edit, boite, equipe, tasks,
                   manage, push, screens, models, tools, mcp):
        app.include_router(module.router)
    return app
