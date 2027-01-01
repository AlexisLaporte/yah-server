"""La fiche d'un agent pour l'application : la lire, l'écrire, et changer son nom, sa place et son état."""
import pytest
from conftest import ORIGIN, seat, text
from test_equipe import as_person
from test_sessions import publish, session
from test_site import post, read
from test_threads import start, views

DEV = "/api/agents/vitrine%20dev"


@pytest.fixture
def vps(machines):
    seat(machines["serveur"], "vitrine", "vitrine dev", "vitrine seo", boss="vitrine cto")
    seat(machines["serveur"], "autre", boss="autre cto")
    return machines["serveur"]


def change(client, path, status=200, **body):
    answer = post(client, path, **body)
    assert answer.status_code == status, answer.text
    return answer.json()


def test_only_the_person_reads_and_writes(app_client, vps):
    for path in (DEV, f"{DEV}/card/1", "/api/agents/choices", "/api/models"):
        assert vps.call("GET", path).status_code == 403 and app_client.get(path).status_code == 401
    for path in ("/api/agents", *(f"{DEV}/{one}" for one in ("card", "place", "name", "long-name", "team", "archive"))):
        assert post(app_client, path, origin="https://ailleurs.fr").status_code == 403, path
        assert app_client.post(path, json={}, headers={"Origin": ORIGIN}).status_code in (401, 403), path
        assert vps.call("POST", path, json={}, headers={"Origin": ORIGIN}).status_code == 403, path
    assert app_client.get("/api/agents/inconnu", headers=as_person()).status_code == 404


def test_she_writes_a_card_on_the_version_she_read(app_client, vps):
    assert text(vps, "/actors/vitrine%20dev/card", "# vitrine dev\nRôle : tu codes.").status_code == 200
    found = read(app_client, DEV)
    assert found["card"]["text"].startswith("# vitrine dev") and [one["version"] for one in found["versions"]] == [1]
    written = change(app_client, f"{DEV}/card", text="# vitrine dev\r\nRôle : tu codes la vitrine.", version=1)
    assert (written["card"]["version"], written["card"]["by"], written["card"]["text"]) == (2, "Camille", "# vitrine dev\nRôle : tu codes la vitrine.")
    change(app_client, f"{DEV}/card", 412, text="# vitrine dev\nEncore", version=1)
    change(app_client, f"{DEV}/card", 422, text="", version=2)
    assert read(app_client, f"{DEV}/card/1")["text"].endswith("tu codes.")
    assert app_client.get(f"{DEV}/card/9", headers=as_person()).status_code == 404
    assert change(app_client, "/api/agents/vitrine%20seo/card", text="# vitrine seo\nRôle : tu réfères.", version=0)["card"]["version"] == 1


def test_she_names_and_places_an_agent(app_client, vps):
    found = read(app_client, DEV)
    assert (found["group"], found["team"], found["manager"], found["helps"]) == ("vitrine", "vitrine", "vitrine cto", None)
    choices = read(app_client, "/api/agents/choices")
    assert choices["groups"] == ["autre", "vitrine", "_"] and {"name": "autre", "lead": "autre cto", "group": "autre"} in choices["teams"]
    assert change(app_client, f"{DEV}/long-name", longName="  Développeur  du site ")["longName"] == "Développeur du site"
    helping = change(app_client, f"{DEV}/place", group="vitrine", team="vitrine", helps="autre", version=found["version"])
    assert helping["helps"] == "autre"
    change(app_client, f"{DEV}/place", 412, group="autre", team=None, helps=None, version=found["version"])
    # Une équipe oubliée ne se confond pas avec aucune équipe.
    change(app_client, f"{DEV}/place", 422, group="autre", version=helping["version"])
    moved = change(app_client, f"{DEV}/place", group="_", team=None, helps=None, version=helping["version"])
    assert (moved["group"], moved["team"], moved["helps"]) == ("_", None, None)
    named = change(app_client, f"{DEV}/name", name="vitrine code", version=moved["version"])
    assert (named["name"], named["formerNames"], named["longName"]) == ("vitrine code", ["vitrine dev"], "Développeur du site")
    # L'ancien nom mène toujours à lui.
    assert read(app_client, DEV)["name"] == "vitrine code"
    change(app_client, f"{DEV}/name", 409, name="vitrine seo", version=named["version"])


def test_she_changes_the_team_an_agent_leads(app_client, vps):
    assert "team" in read(app_client, "/api/agents/vitrine%20cto")["can"] and "team" not in read(app_client, DEV)["can"]
    assert change(app_client, "/api/agents/vitrine%20cto/team", name="le site")["leads"] == "le site"
    handed = change(app_client, "/api/agents/vitrine%20cto/team", lead="vitrine dev")
    assert (handed["leads"], handed["manager"]) == (None, "vitrine dev") and read(app_client, DEV)["leads"] == "le site"
    change(app_client, "/api/agents/vitrine%20cto/team", 409, name="autre nom")


def test_she_creates_archives_and_reopens(app_client, vps):
    made = change(app_client, "/api/agents", 201, name="vitrine ui", group="vitrine", team="vitrine")
    assert (made["manager"], made["card"], made["version"]) == ("vitrine cto", None, 1)
    change(app_client, "/api/agents", 412, name="vitrine ui", group="vitrine")
    change(app_client, "/api/agents", 422, name="autre ui", group="vitrine", team="inconnue")
    # Sous un agent qui ne dirigeait encore personne.
    assert change(app_client, "/api/agents", 201, name="vitrine stage", group="vitrine", under="vitrine ui")["manager"] == "vitrine ui"
    kept = read(app_client, "/api/agents/vitrine%20ui")
    assert "archive" not in kept["can"] and "vitrine stage" in kept["archiveBlocked"]
    change(app_client, "/api/agents/vitrine%20ui/archive", 409, version=kept["version"])
    publish(vps, session("vitrine dev"))
    assert "serveur" in read(app_client, DEV)["archiveBlocked"]
    publish(vps, session("vitrine dev", closed=True))
    asked = start(vps, "vitrine dev", role="vitrine cto")["id"]
    gone = change(app_client, f"{DEV}/archive", version=read(app_client, DEV)["version"])
    assert (gone["isActive"], gone["can"], gone["archiveBlocked"]) == (False, ["reopen"], None)
    # Ce qu'il portait revient à qui le lui a demandé.
    assert asked in views(vps, "vitrine cto")["news"]
    change(app_client, f"{DEV}/long-name", 409, longName="x")
    back = change(app_client, f"{DEV}/place", group="vitrine", team="vitrine", helps=None, version=gone["version"])
    assert back["isActive"] and back["manager"] == "vitrine cto"


def test_the_models_are_listed(app_client):
    found = read(app_client, "/api/models")
    assert found and all(one["name"] and one["line"] and one["body"] for one in found)


def test_she_places_an_agent_under_another(app_client, vps):
    """`under` mène aussi sous un agent qui ne dirigeait personne, et refuse une boucle."""
    seo = "/api/agents/vitrine%20seo"
    found = read(app_client, seo)
    placed = change(app_client, f"{seo}/place", group="vitrine", team=None, helps=None, under="vitrine dev", version=found["version"])
    assert (placed["manager"], placed["group"]) == ("vitrine dev", "vitrine")
    before = read(app_client, DEV)
    looped = post(app_client, f"{DEV}/place", group="vitrine", team=None, helps=None, under="vitrine seo", version=before["version"])
    assert looped.status_code in (409, 422), looped.text
    lost = post(app_client, f"{seo}/place", group="vitrine", team=None, helps=None, under="inconnu", version=placed["version"])
    assert 400 <= lost.status_code < 500 and read(app_client, DEV)["manager"] == "vitrine cto", lost.text
