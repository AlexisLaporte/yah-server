"""Une seconde organisation pour une même personne : à elle seule, sous son adresse, sans que rien ne passe de l'une à l'autre."""
import contextvars
import json
import os
import uuid

import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import DOOR, Online, as_machine, doored, durable, enter, service  # noqa: F401
from test_sessions import sid
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_post import address, base_of, box, commons, host, hour  # noqa: F401
from yah import cli, push, space
from yah.auth import new_token, token_digest
from yah.host import places

pytestmark = pytest.mark.usefixtures("lit")
HERE = {"Origin": ORIGIN}


@pytest.fixture
def online(server, tmp_path):
    """Camille a « camille », puis « potager » ; Lou a la sienne."""
    made = Online(server, tmp_path)
    base = made.base(server, "yah_potager")
    made.tokens["potager"] = new_token()
    with made.owner(base) as conn:
        conn.execute("INSERT INTO machines (name) VALUES ('serveur')")
        conn.execute("""WITH made AS (INSERT INTO machine_keys (machine, public_key, approved_by) VALUES ('serveur', %s, 'compte') RETURNING id)
                        INSERT INTO machine_tokens (token_sha256, key_id, expires_at) SELECT %s, id, now() + interval '1 hour' FROM made""", (os.urandom(32), token_digest(made.tokens["potager"])))
    made.spaces.append({"name": "potager", "account": made.accounts["Camille"], "database": made.url("yah_potager", base), "workspace_root": "/home/potager", "timezone": "Europe/Paris"})
    made.spaces[-1]["home"] = False
    made.file.write_text(json.dumps(made.spaces))
    return made


def tasks(host, prefix=""):  # noqa: F811
    return [one["subject"] for one in host.get(f"{prefix}/api/tasks?which=mine").json()["tasks"]]


def add(host, subject, prefix=""):  # noqa: F811
    made = host.post(f"{prefix}/api/tasks", json={"subject": subject, "human": "personne"}, headers=HERE)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def test_nothing_passes_from_one_to_the_other(host, online, service):  # noqa: F811
    enter(host, service, "camille")
    assert [(one["name"], one["isHome"], one["waiting"]) for one in host.get("/api/organisations").json()] == [("camille", True, 0), ("potager", False, 0)]
    first, second = add(host, "Payer la facture"), add(host, "Arroser", "/o/potager")
    assert tasks(host) == tasks(host, "/o/camille") == ["Payer la facture"] and tasks(host, "/o/potager") == ["Arroser"]
    assert [one["waiting"] for one in host.get("/api/organisations").json()] == [1, 1]
    # Le même numéro, une autre tâche.
    seen = host.get(f"/o/potager/api/tasks/{second}").json()["upTo"]
    assert first == second and host.post(f"/o/potager/api/tasks/{second}/close", json={"upTo": seen}, headers=HERE).status_code == 200
    assert tasks(host) == ["Payer la facture"] and tasks(host, "/o/potager") == []
    assert host.get("/o/potager/api/team").json()["hasAccount"] is True


def test_the_file_names_the_first_one(online):
    """L'ordre des lignes n'ouvre rien : une seule est la première, dite, ou le service ne démarre pas."""
    def read(spaces):
        online.file.write_text(json.dumps(spaces))
        return {one.name: one.is_home for one in places(str(online.file), online.url("yah_commons", online.commons))}
    said_ = {"camille": True, "lou": True, "potager": False}
    assert read(online.spaces) == read(online.spaces[::-1]) == said_
    first, lou_, second = online.spaces
    # Oublier de le dire, ou retirer la première, arrête le démarrage au lieu d'ouvrir la seconde.
    unsaid = {name: value for name, value in second.items() if name != "home"}
    for wrong in ([first, unsaid], [{**first, "home": False}, second], [first, {**second, "home": True}], [first, {**second, "home": "non"}], [second], [second, lou_]):
        with pytest.raises(RuntimeError, match="YAH_SPACES"):
            read(wrong)


def test_leaving_everywhere_forgets_the_devices_of_both(host, online, service):  # noqa: F811
    enter(host, service, "camille")
    bases = [base_of(online.spaces[0]), base_of(online.spaces[2])]
    for base in bases:
        with online.owner(base) as conn:
            conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth, person) VALUES ('https://push.test/1', 'x', 'x', 'x')")
    assert host.post("/compte/sortir-partout", headers=HERE).status_code == 303
    for base in bases:
        with online.owner(base) as conn:
            assert conn.execute("SELECT count(*) AS n FROM push_subscriptions").fetchone()["n"] == 0


def test_a_page_without_prefixed_links_is_not_served(host, online, service):  # noqa: F811
    """Un formulaire de l'une agirait sur l'autre : rien que l'API et les fichiers de l'application."""
    enter(host, service, "camille")
    number_ = add(host, "Arroser", "/o/potager")
    for path in ("a-faire", "taches", f"boite/{number_}", "projet/jardin", "", "reglages", "compte", "api"):
        answer = host.get(f"/o/potager/{path}")
        assert answer.status_code == 404 and "Arroser" not in answer.text, path
    assert host.post(f"/o/potager/boite/{number_}/fermer", data={}, headers=HERE).status_code == 404


def test_the_others_stay_in_the_first(host, online, service, lou, go, role, linked):  # noqa: F811
    """Lou est dans un groupe de Camille : la seconde organisation n'existe pour elle ni par son adresse, ni par ses groupes, et son nom n'y entre pas."""
    linked("camille")
    add(host, "Rendez-vous médical", "/o/potager")
    assert host.post("/o/potager/api/groups", json={"name": "mare"}, headers=HERE).status_code == 201
    page = lou().text
    assert "mare" in page and "médical" not in page
    linked("lou")
    assert [one["name"] for one in host.get("/api/organisations").json()] == ["lou"]
    assert host.get("/o/potager/api/tasks").status_code == host.get("/o/inconnue/api/tasks").status_code == 404
    linked("camille")
    assert host.get("/o/potager/api/groups/mare").json()["people"] == []
    # Une place se donne dans la première seulement : le groupe « jardin » de la seconde n'y est pas.
    host.post("/o/potager/api/groups", json={"name": "verger"}, headers=HERE)
    assert go("camille", "membres", account=online.accounts["Lou"], group="verger", gesture="ajouter").status_code == 404


def test_its_machines_have_their_own_door(host, online, service):  # noqa: F811
    host.cookies.clear()
    own = {**as_machine(online, "camille"), "Authorization": f"Bearer {online.tokens['potager']}", "Yah-Role": "chef", "Yah-Session": sid()}
    assert host.get("/m/potager/team", headers=own).status_code == 200
    assert [host.get(f"/m/{name}/preferences", headers=headers).json()["organisation"] for name, headers in (("potager", own), ("camille", as_machine(online, "camille")))] == ["potager", "camille"]
    ids = [host.get(f"/m/{name}/preferences", headers=headers).json()["organisationId"] for name, headers in (("potager", own), ("camille", as_machine(online, "camille")))]
    assert len({uuid.UUID(one) for one in ids}) == 2
    assert host.get("/m/camille/team", headers=own).status_code == host.get("/m/potager/team", headers=as_machine(online, "camille")).status_code == 401
    assert host.put("/m/potager/projects/jardin", json={"status": "active", "folder": None}, headers={**own, "If-None-Match": "*"}).status_code == 200
    assert host.put("/m/potager/actors/semis", json={"group": "jardin", "manager": None, "status": "active"}, headers={**own, "If-None-Match": "*"}).status_code == 200
    # Aucune autre personne n'y est : rien à lui écrire, aucun projet partagé.
    for tool, arguments in (("send", {"to_person": "Lou", "subject": "x", "message": "x"}), ("project", {"action": "list"})):
        refused = host.post(f"/m/potager/tools/{tool}", json={"arguments": arguments}, headers={**own, "Yah-Role": "semis"})
        assert refused.status_code == 422 and "missing" not in refused.text, (tool, refused.status_code, refused.text)


def test_losing_the_first_does_not_promote_the_second(host, online, service):  # noqa: F811
    enter(host, service, "camille")
    app = host.app
    while not hasattr(app, "spaces"):
        app = app.app
    app.spaces.pop("camille")
    assert host.get("/api/tasks").headers["location"] == "/groupes" and host.get("/api/membres").status_code in (404, 409)
    assert host.get("/o/potager/api/tasks").status_code == 200


def test_an_alert_and_an_email_lead_to_the_right_one(host, online, service, hour, commons):  # noqa: F811
    """Le même numéro existe des deux côtés : l'adresse dit de quelle organisation il s'agit."""
    address(commons, online, "camille")
    hour()
    own = {**as_machine(online, "camille"), "Authorization": f"Bearer {online.tokens['potager']}", "Yah-Role": "semis", "Yah-Session": sid()}
    assert host.put("/m/potager/projects/jardin", json={"status": "active", "folder": None}, headers={**own, "If-None-Match": "*"}).status_code == 200
    assert host.put("/m/potager/actors/semis", json={"group": "jardin", "manager": None, "status": "active"}, headers={**own, "If-None-Match": "*"}).status_code == 200
    number_ = number(said(host.post("/m/potager/tools/ask", json={"arguments": {"action": "ask", "subject": "Quelle haie ?", "text": "Laurier ou charme ?", "options": ["Charme", "Laurier"], "about": "haie"}}, headers=own)))
    (letter,) = hour()
    assert "Quelle haie ?" in str(letter) and f"{ORIGIN}/o/potager/boite/{number_}" in str(letter) and f"{ORIGIN}/boite/{number_}" not in str(letter)
    assert hour() == []

    def alert(prefix):
        space.enter(space.Space("x", prefix=prefix))
        return push.payload({"id": 3, "blocking": False, "author": "semis", "subject": "Quelle haie ?"})
    first, second = (contextvars.copy_context().run(alert, one) for one in ("", "/o/potager"))
    assert (first["url"], second["url"]) == ("/boite/3", "/o/potager/boite/3") and first["tag"] != second["tag"]


@pytest.fixture
def lasting(online, monkeypatch, capsys):
    """Une machine de plus dans « potager », par la commande d'administration."""
    monkeypatch.setenv("YAH_DOOR", f"camille={DOOR}")
    monkeypatch.setenv("YAH_SPACES", str(online.file))

    def add(name, action="add"):
        base = base_of(next(one for one in online.spaces if one["name"] == name))
        monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", online.url("yah_owner", base))
        cli.main(["machine", action, "poste"])
        return capsys.readouterr().out.strip()
    return add


def test_the_door_serves_every_organisation_of_its_person_and_no_other(doored, lasting):  # noqa: F811
    own = {**durable(), "Authorization": f"Bearer {lasting('potager')}"}
    assert doored.get(f"{DOOR}/m/potager/preferences", headers=own).json()["organisation"] == "potager"
    assert doored.get(f"{DOOR}/m/camille/preferences", headers=durable()).json()["organisation"] == doored.get(f"{DOOR}/preferences", headers=durable()).json()["organisation"] == "camille"
    # Chaque jeton dans la sienne ; Lou n'est pas derrière cette porte ; sans Access, ou à l'adresse du service, rien.
    for address, headers in ((f"{DOOR}/team", own), (f"{DOOR}/m/camille/team", own), (f"{DOOR}/m/potager/team", durable()), (f"{DOOR}/m/lou/team", durable("lou")), (f"{DOOR}/m/lou/team", own),
                             (f"{DOOR}/m/inconnue/team", own), (f"{DOOR}/m/potager/team", {"Authorization": own["Authorization"]}), (f"{ORIGIN}/m/potager/team", own)):
        assert doored.get(address, headers=headers).status_code == 401, address
    # Ni page, ni détour : seules les routes d'une machine.
    for path in ("api/tasks", "a-faire", "machines/enrol", "", "m/potager/team", "../lou/team", "%2e%2e/lou/team", "/team"):
        assert doored.get(f"{DOOR}/m/potager/{path}", headers=own).status_code in (401, 404), path


def test_only_a_further_organisation_behind_the_door_gets_a_lasting_token(online, lasting, monkeypatch):
    for name in ("camille", "lou"):
        for action in ("add", "rotate"):
            with pytest.raises(SystemExit, match="aucun jeton durable"):
                lasting(name, action)
    first = lasting("potager")
    assert first.startswith("yah_") and lasting("potager", "rotate") != first
    monkeypatch.setenv("YAH_DOOR", "")
    with pytest.raises(SystemExit, match="aucun jeton durable"):
        lasting("potager", "rotate")


def test_lit_the_application_opens_there_and_stays_there(host, online, service, monkeypatch):  # noqa: F811
    enter(host, service, "camille")
    number_ = add(host, "Arroser", "/o/potager")
    there = ("/a-faire", f"/a-faire/{number_}", "/taches", f"/taches/{number_}", "/groupe", "/groupe/jardin", "/groupe/jardin/agent", "/equipe", "/equipe/jardin%20coo", "/equipe/jardin%20coo/fiche",
             "/conversation/jardin%20coo", f"/ecran/{sid()}", "/reglages", "/archives")
    monkeypatch.setenv("YAH_SCREENS", "1")
    assert {host.get(f"/o/potager{one}").status_code for one in there} == {404}
    monkeypatch.setenv("YAH_SCREENS_SUITE", "1")
    for one in there:
        answer = host.get(f"/o/potager{one}", follow_redirects=False)
        assert answer.status_code == 200 and 'data-screens="new suite"' in answer.text, one
    # Un renvoi garde l'organisation ; dans la première, il reste sans préfixe.
    for old, new in ((f"/boite/{number_}", f"/taches/{number_}"), (f"/demande/{number_}", f"/taches/{number_}"), ("/projet/jardin", "/groupe/jardin"), ("/projet/jardin/role", "/groupe/jardin/agent"),
                     ("/role/jardin%20coo", "/equipe/jardin%20coo/fiche")):
        assert host.get(f"/o/potager{old}", follow_redirects=False).headers["location"] == f"/o/potager{new}", old
        assert host.get(old, follow_redirects=False).headers["location"] == new, old
    # Les pages du serveur, leurs formulaires et les pages du service n'y sont toujours pas.
    for one in ("/historique", "/edit", "/projets/nouveau", "/projet/_", "/projet/_/role", "/projet/jardin/archiver", "/compte", "/", "/boite"):
        assert host.get(f"/o/potager{one}", follow_redirects=False).status_code == 404, one
    for one in ("/projet/jardin/tache", f"/boite/{number_}", "/reglages", "/role/jardin%20coo", "/taches"):
        assert host.post(f"/o/potager{one}", headers=HERE).status_code == 404, one
    assert "cette page n'existe pas" not in host.post("/o/potager/push/test", json={"endpoint": "https://push.test/1"}, headers=HERE).text
    # Lou n'y entre pas.
    enter(host, service, "lou")
    assert host.get("/o/potager/taches", follow_redirects=False).status_code == 404
