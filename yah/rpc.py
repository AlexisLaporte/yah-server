"""Le transport HTTP de MCP réduit à ce que des outils demandent : une requête, une réponse JSON, aucun flux ni état gardé."""
from collections.abc import Callable

from fastapi import Response
from fastapi.responses import JSONResponse

# La plus récente d'abord : proposée à un client qui en demande une autre. Une version sans « initialize » (2026-07-28)
# essaie d'abord server/discover ; « méthode inconnue » la fait revenir à celles-ci.
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
INVALID, UNKNOWN, BAD_PARAMS = -32600, -32601, -32602


def no_stream() -> Response:
    """Un client y ouvrirait un flux : yah n'en a pas."""
    return Response(status_code=405, headers={"Allow": "POST"})


def answer(message: object, version: str, instructions: str, tools: list[dict], call: Callable[[str, dict], tuple[str, bool]]) -> Response:
    """`tools` : ceux que voit cet appelant, seuls appelables. `call` rend le texte de l'outil, et si c'est un refus."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return failed(None, INVALID, "un message JSON-RPC 2.0 attendu, un seul par requête", 400)
    if "id" not in message or "method" not in message:
        return Response(status_code=202)
    number, method, params = message["id"], message["method"], message.get("params") or {}
    if not isinstance(params, dict):
        return failed(number, BAD_PARAMS, "paramètres illisibles")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return done(number, {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                             "serverInfo": {"name": "yah", "version": version}, "instructions": instructions})
    if method == "ping":
        return done(number, {})
    if method == "tools/list":
        return done(number, {"tools": tools})
    if method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if name not in [one["name"] for one in tools] or not isinstance(arguments, dict):
            return failed(number, BAD_PARAMS, f"outil inconnu, ou paramètres illisibles : {name}")
        text, is_refused = call(name, arguments)
        return done(number, {"content": [{"type": "text", "text": text}], "isError": is_refused})
    return failed(number, UNKNOWN, f"méthode inconnue : {method}")


def done(number: object, result: dict) -> Response:
    return JSONResponse({"jsonrpc": "2.0", "id": number, "result": result})


def failed(number: object, code: int, said: str, status: int = 200) -> Response:
    return JSONResponse({"jsonrpc": "2.0", "id": number, "error": {"code": code, "message": said}}, status)
