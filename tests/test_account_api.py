"""La recherche, les réglages, la pause et les archives, pour l'application."""
import pytest
from conftest import ORIGIN, actor, project, seat, text
from test_equipe import as_person
from test_site import post, read
from test_threads import start


@pytest.fixture
def vps(machines):
    seat(machines["serveur"], "vitrine", "vitrine dev", boss="vitrine cto")
    assert text(machines["serveur"], "/actors/vitrine%20dev/card", "# vitrine dev\nRôle : tu écris le catalogue en ligne, " + "et le reste " * 30).status_code == 200
    return machines["serveur"]


def test_only_the_person_reads_and_writes(app_client, vps):
    for path in ("/api/search?q=x", "/api/settings", "/api/archives"):
        assert vps.call("GET", path).status_code == 403 and app_client.get(path).status_code == 401
    for path in ("/api/settings", "/api/settings/pause"):
        assert post(app_client, path, origin="https://ailleurs.fr").status_code == 403
        assert app_client.post(path, json={}, headers={"Origin": ORIGIN}).status_code in (401, 403)
        assert vps.call("POST", path, json={}, headers={"Origin": ORIGIN}).status_code == 403


def test_one_search_finds_tasks_agents_groups_and_texts(app_client, vps):
    asked = start(vps, "vitrine dev", role="vitrine cto", subject="Refaire le catalogue")["id"]
    over = start(vps, "personne", role="vitrine cto", subject="Valider le catalogue")["id"]
    assert post(app_client, f"/api/tasks/{over}/done", upTo=over).status_code == 200
    found = read(app_client, "/api/search?q=Catalogue")
    assert ([one["id"] for one in found["open"]], [one["id"] for one in found["closed"]]) == ([asked], [over]) and not found["hasMoreOpen"]
    (card,) = found["texts"]
    assert (card["kind"], card["name"]) == ("role", "vitrine dev") and "catalogue en ligne" in card["excerpt"] and card["excerpt"].endswith("…")
    named = read(app_client, "/api/search?q=vitrine")
    assert named["groups"] == ["vitrine"] and {one["name"] for one in named["agents"]} == {"vitrine cto", "vitrine dev"}
    # Sans accent, et par le nom long.
    assert post(app_client, "/api/agents/vitrine%20dev/long-name", longName="Développeur").status_code == 200
    assert [one["longName"] for one in read(app_client, "/api/search?q=developpeur")["agents"]] == ["Développeur"]
    for empty in ("", "%20", "zzz"):
        assert not any(read(app_client, f"/api/search?q={empty}").values()), empty


def test_she_changes_the_rules_and_pauses(app_client, vps):
    found = read(app_client, "/api/settings")
    assert (found["version"], found["paused"], found["history"]) == (0, None, [])
    changed = post(app_client, "/api/settings", version=0, rules={**found["rules"], "morning": 9})
    assert changed.status_code == 200 and changed.json()["rules"]["morning"] == 9
    assert changed.json()["history"][0]["changes"] == [{"rule": "morning", "before": 8, "after": 9}] and changed.json()["history"][0]["by"] == "Camille"
    assert post(app_client, "/api/settings", version=0, rules=found["rules"]).status_code == 409
    assert post(app_client, "/api/settings", version=1, rules={**found["rules"], "morning": 30}).status_code == 422
    assert vps.call("GET", "/preferences").json()["rules"]["morning"] == 9
    assert post(app_client, "/api/settings/pause", on=True).json()["paused"]["by"] == "Camille (page)"
    assert vps.call("GET", "/delivery").json()["paused"] is not None
    assert post(app_client, "/api/settings/pause", on=False).json()["paused"] is None


def test_the_archives(app_client, vps):
    assert actor(vps, "vitrine dev", group="vitrine", manager="vitrine cto", status="archived").status_code == 200
    seat(vps, "ancien", boss="ancien cto")
    assert actor(vps, "ancien cto", group="ancien", status="archived").status_code == 200
    assert project(vps, "ancien", status="archived").status_code == 200
    found = read(app_client, "/api/archives")
    assert [(one["name"], one["agents"]) for one in found["groups"]] == [("ancien", 1)] and [(one["name"], one["group"]) for one in found["agents"]] == [("vitrine dev", "vitrine")]
    page = app_client.get("/archives", headers=as_person()).text
    assert "ancien" in page and "vitrine dev" in page
