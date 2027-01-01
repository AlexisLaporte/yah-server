"""Un groupe pour l'application : le lire, écrire ses textes, changer sa couleur, son dossier et son état ; et une tâche neuve."""
import pytest
from conftest import ORIGIN, seat
from test_equipe import as_person
from test_sessions import publish, session
from test_site import post, read
from test_threads import start

ONE = "/api/groups/vitrine"


@pytest.fixture
def vps(machines):
    seat(machines["serveur"], "vitrine", "vitrine dev", boss="vitrine cto")
    seat(machines["serveur"], "autre", boss="autre cto")
    return machines["serveur"]


def change(client, path, status=200, **body):
    answer = post(client, path, **body)
    assert answer.status_code == status, answer.text
    return answer.json()


def test_only_the_person_reads_and_writes(app_client, vps):
    assert vps.call("GET", ONE).status_code == 403 and app_client.get(ONE).status_code == 401
    for path in ("/api/groups", "/api/tasks", *(f"{ONE}/{one}" for one in ("text/brief", "folder", "color", "archive", "reopen"))):
        assert post(app_client, path, origin="https://ailleurs.fr").status_code == 403, path
        assert app_client.post(path, json={}, headers={"Origin": ORIGIN}).status_code in (401, 403), path
        assert vps.call("POST", path, json={}, headers={"Origin": ORIGIN}).status_code == 403, path
    for path in ("/api/groups/inconnu", "/api/groups/_"):
        assert app_client.get(path, headers=as_person()).status_code == 404, path


def test_she_writes_both_texts_on_the_version_she_read(app_client, vps):
    had = read(app_client, ONE)["current"]
    for kind in ("brief", "current"):
        version = (read(app_client, ONE)[kind] or {"version": 0})["version"]
        written = change(app_client, f"{ONE}/text/{kind}", text=f"# {kind}\r\nNeuf.", version=version)[kind]
        assert (written["text"], written["version"], written["by"]) == (f"# {kind}\nNeuf.", version + 1, "Camille")
        change(app_client, f"{ONE}/text/{kind}", 412, text="Encore", version=version)
        change(app_client, f"{ONE}/text/{kind}", 422, text="", version=version + 1)
    assert read(app_client, ONE)["current"] != had
    change(app_client, f"{ONE}/text/role", 422, text="x", version=0)


def test_she_creates_paints_and_moves_a_group(app_client, vps):
    made = change(app_client, "/api/groups", 201, name="jardin")
    assert (made["name"], made["isActive"], made["brief"], made["people"], made["archivedRoles"]) == ("jardin", True, None, [], [])
    assert made["can"] == ["write", "color", "folder", "task", "archive"]
    change(app_client, "/api/groups", 412, name="jardin")
    assert change(app_client, "/api/groups/jardin/color", color=made["colors"][0])["color"] == made["colors"][0]
    change(app_client, "/api/groups/jardin/color", 422, color="fluo")
    assert change(app_client, "/api/groups/jardin/color", color=None)["color"] is None
    moved = change(app_client, "/api/groups/jardin/folder", folder="/data/jardin/site", version=made["version"])
    assert moved["folder"] == "/data/jardin/site" and moved["version"] == made["version"] + 1
    change(app_client, "/api/groups/jardin/folder", 412, folder=None, version=made["version"])


def test_she_archives_what_she_saw_and_reopens_with_whom_she_wants(app_client, vps):
    seen = read(app_client, ONE)
    start(vps, "vitrine dev", role="vitrine cto", subject="Refaire la page")
    change(app_client, f"{ONE}/archive", 412, stamp=seen["archive"]["stamp"])
    now = read(app_client, ONE)["archive"]
    assert now["tasks"] == 1 and set(now["roles"]) == {"vitrine cto", "vitrine dev"}
    shut = change(app_client, f"{ONE}/archive", stamp=now["stamp"])
    assert (shut["isActive"], shut["can"], shut["archive"]) == (False, ["reopen"], None)
    assert {(one["name"], one["isTogether"]) for one in shut["archivedRoles"]} == {("vitrine cto", True), ("vitrine dev", True)}
    change(app_client, f"{ONE}/color", 409, color=None)
    change(app_client, f"{ONE}/text/brief", 409, text="x", version=0)
    again = change(app_client, f"{ONE}/reopen", roles=["vitrine cto"], version=shut["version"])
    assert again["isActive"] and again["archive"]["roles"] == ["vitrine cto"]


def test_an_open_session_holds_it(app_client, vps):
    publish(vps, session(role="vitrine dev"))
    found = read(app_client, ONE)
    assert "archive" not in found["can"] and "vitrine dev" in found["archiveBlocked"]
    assert change(app_client, f"{ONE}/archive", 409, stamp=found["archive"]["stamp"])["detail"] == found["archiveBlocked"]


def test_a_new_task_goes_to_an_agent_or_to_herself(app_client, vps):
    given = change(app_client, "/api/tasks", 201, subject=" Refaire  la page ", text="En bleu.\r\nVite.", role="vitrine dev", group="vitrine")
    assert (given["subject"], given["assignee"], given["author"]) == ("Refaire la page", "vitrine dev", "personne")
    assert given["messages"][0]["text"] == "En bleu.\nVite."
    assert change(app_client, "/api/tasks", 201, subject="Seule", role="vitrine dev")["messages"][0]["text"] == "Seule"
    for role in ({"human": "personne"}, {"role": "personne"}):
        assert change(app_client, "/api/tasks", 201, subject="Payer l'eau", **role)["assignee"] == "personne", role
    change(app_client, "/api/tasks", 422, subject="x", role="vitrine dev", group="autre")
    change(app_client, "/api/tasks", 422, subject="x")
    change(app_client, "/api/tasks", 422, subject="x" * 121, role="vitrine dev")
    change(app_client, "/api/tasks", 404, subject="x", role="inconnu")
    # À une autre personne : là où d'autres entrent, seulement.
    change(app_client, "/api/tasks", 404, subject="x", human="Lou", group="vitrine")
