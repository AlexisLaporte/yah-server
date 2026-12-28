"""Deux espaces dans le même service : chacun a sa base, ses réglages, son dossier et son fuseau, sans rien voir de l'autre."""
import uuid
from zoneinfo import ZoneInfo

import conftest
import psycopg
import pytest
from fastapi.testclient import TestClient
from test_equipe import as_person
from test_preferences import save
from yah import agenda, settings
from yah.app import create_app
from yah.entry import ByAccess
from yah.push import Push
from yah.space import Space, here


@pytest.fixture
def two(server):
    """Deux applications ouvertes en même temps, dans ce processus."""
    def make(space):
        name = f"t_{uuid.uuid4().hex[:12]}"
        with psycopg.connect(server["admin"], autocommit=True) as conn:
            conn.execute(f"CREATE DATABASE {name} TEMPLATE yah_template OWNER yah_owner")
        app = create_app(f"postgresql://yah_app@/{name}?host={server['sock']}", ByAccess(conftest.ACCESS, conftest.PEOPLE), Push(None), space)

        @app.get("/seen")
        def seen() -> dict:
            return {"root": settings.workspace_root(), "zone": str(settings.timezone()), "hour": agenda.clock().hour}
        return TestClient(app)
    with make(Space()) as one, make(Space("lou", "/home/lou/", ZoneInfo("Pacific/Kiritimati"))) as other:
        yield one, other


def test_each_space_keeps_its_own(two):
    one, other = two
    assert save(one, 0, morning=11, noticeDays=9).status_code == 303
    assert save(other, 0, morning=6).status_code == 303
    rules = [client.get("/api/preferences", headers=as_person()).json() for client in two]
    assert [(each["morning"], each["noticeDays"]) for each in rules] == [(11, 9), (6, 3)]
    first, second = (client.get("/seen").json() for client in two)
    assert (first["root"], first["zone"]) == ("/data/", "Europe/Paris") and (second["root"], second["zone"]) == ("/home/lou/", "Pacific/Kiritimati")
    assert first["hour"] != second["hour"]
    # L'horloge de chacun vit chez lui, et rien ne reste posé hors des applications.
    assert one.app.state.clock.space is not other.app.state.clock.space and here().workspace_root is None
