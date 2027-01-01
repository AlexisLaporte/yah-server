"""Une adresse inconnue, ouverte dans un navigateur : une page qui le dit, pas du JSON. Vaut pour l'application et pour le service en ligne."""
from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse
from starlette.exceptions import HTTPException

from . import ui
from .routes.edit import HEADERS


async def missing(request: Request, error: HTTPException) -> Response:
    """Une machine, un geste et tout autre refus gardent la réponse habituelle."""
    if error.status_code != 404 or request.method != "GET" or "text/html" not in request.headers.get("accept", ""):
        return await http_exception_handler(request, error)
    return HTMLResponse(ui.missing_page(error.detail if isinstance(error.detail, str) and error.detail != "Not Found" else ""), 404, HEADERS)


def say_lost(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, missing)
