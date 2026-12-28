"""Le journal du service (yah/journal.py)."""
import asyncio
import logging

from yah import journal


def lines(caplog, status: int, path: str = "/team") -> list[str]:
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def nothing(*_):
        return None

    caplog.clear()
    scope = {"type": "http", "method": "GET", "path": path, "query_string": b"q=un-nom"}
    with caplog.at_level(logging.WARNING, logger="yah.journal"):
        asyncio.run(journal.Journal(app)(scope, nothing, nothing))
    return [one.getMessage() for one in caplog.records]


def test_only_failures_and_slow_answers_are_written(caplog, monkeypatch):
    assert lines(caplog, 200) == lines(caplog, 304) == []
    (refused,) = lines(caplog, 409, "/threads/12\nfaux")
    # Un chemin ne peut pas ajouter une ligne, et la recherche n'y est pas.
    assert refused.startswith(r"GET '/threads/12\nfaux' 409 en ") and "un-nom" not in refused
    monkeypatch.setattr(journal, "SLOW_S", 0)
    assert len(lines(caplog, 200)) == 1


def test_the_access_log_of_uvicorn_is_silent():
    journal.Journal(None)
    assert logging.getLogger("uvicorn.access").disabled
