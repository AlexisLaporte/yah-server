"""Les groupes : statut, dossier de travail, brief et en cours."""
from conftest import actor, based_on, found, project, seat, sid, text


def test_a_project_is_created_read_and_archived(machines):
    vps = machines["serveur"]
    created = project(vps, "jardin", folder="/data/missions/jardin")
    assert created.status_code == 200 and created.headers["ETag"] == '"1"'
    assert {k: created.json()[k] for k in ("name", "status", "folder", "version", "brief", "current")} == {
        "name": "jardin", "status": "active", "folder": "/data/missions/jardin", "version": 1, "brief": None, "current": None}
    assert found(vps, "/projects/jardin/brief") is None
    seat(vps, "jardin", boss="jardin coo")
    refused = project(vps, "jardin", status="archived")
    assert refused.status_code == 409 and "jardin coo" in refused.json()["detail"]
    assert actor(vps, "jardin coo", status="archived").status_code == 200
    assert project(vps, "jardin", status="archived").status_code == 200
    # Aucun rôle n'y entre, aucun texte ne s'y écrit, et il se rouvre.
    assert actor(vps, "jardin ui", group="jardin").status_code == 422
    assert text(vps, "/projects/jardin/brief", "x").status_code == 409
    assert project(vps, "jardin", status="active").json()["version"] == 3
    assert [one["status"] for one in found(vps, "/projects/jardin/history")["versions"]] == ["active", "archived", "active"]


def test_the_folder_has_a_fixed_form_and_belongs_to_the_managers(machines):
    vps = machines["serveur"]
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    for bad in ("/home/camille", "/data/", "/data/../etc", "/data/.claude", "relatif", "/data/a/b/c/d/e/f/g", "/data/a b"):
        assert project(vps, "jardin", by="jardin coo", folder=bad).status_code == 422, bad
    refused = project(vps, "jardin", by="jardin ui", folder="/data/jardin")
    assert refused.status_code == 403 and "jardin coo" in refused.json()["detail"]
    assert project(vps, "jardin", by="jardin coo", folder="/data/jardin").status_code == 200
    assert project(vps, "jardin", by="jardin coo", folder=None).status_code == 200
    assert found(vps, "/projects/jardin")["folder"] is None
    for name, status in (("_", 409), ("Majuscule", 404)):
        answer = vps.call("PUT", f"/projects/{name}", role="x", session=sid(), headers=based_on(None),
                          json={"status": "active", "folder": None})
        assert answer.status_code == status
    unsigned = vps.call("PUT", "/projects/neuf", session=sid(), headers=based_on(None), json={"status": "active", "folder": None})
    assert unsigned.status_code == 400


def test_a_group_has_one_color_everywhere(machines):
    vps = machines["serveur"]
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    assert found(vps, "/projects/jardin")["color"] is None
    before, centre = found(vps, "/projects/jardin"), {"Yah-Surface": "centre"}

    def paint(color, group="jardin", **by):
        return vps.call("PUT", f"/projects/{group}/color", json={"color": color}, **by)

    assert paint("violet", headers=centre).json()["color"] == "violet"
    (one,) = found(vps, f"/projects?since={before['seq']}")["projects"]
    assert (one["color"], one["version"]) == ("violet", before["version"])
    assert {group["group"]: group["color"] for group in found(vps, "/team")["groups"]}["jardin"] == "violet"
    # Une autre écriture du groupe la garde ; un rôle la change aussi, et null la retire.
    assert project(vps, "jardin", by="jardin coo", folder="/data/jardin").json()["color"] == "violet"
    assert paint("sable", role="jardin ui", session=sid()).json()["color"] == "sable"
    assert paint(None, headers=centre).json()["color"] is None
    for refused, code in ((paint("citron", headers=centre), 422), (paint("rose", "inconnu", headers=centre), 404), (paint("rose", "_", headers=centre), 409), (paint("rose"), 400)):
        assert refused.status_code == code, refused.text


def test_the_brief_is_kept_as_written(machines):
    vps = machines["serveur"]
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    brief = "# jardin\n\nLe but :\n- livrer\n\n## Dépôts\n- jardin\n"
    seen = found(vps, "/projects")["seq"]
    assert text(vps, "/projects/jardin/brief", brief).status_code == 200
    read = vps.call("GET", "/projects/jardin/brief")
    assert (read.json()["body"], read.json()["kind"], read.headers["ETag"]) == (brief, "brief", '"1"')
    (one,) = found(vps, f"/projects?since={seen}")["projects"]
    assert (one["brief"], one["version"]) == (1, 1)
    assert text(vps, "/projects/jardin/brief", "x", 7).status_code == 412
    assert text(vps, "/projects/jardin/brief", "x" * 16_001, 1).status_code == 422
    assert text(vps, "/projects/jardin/brief", "## Dossier de travail : /data/x", 1).status_code == 422


def test_only_a_manager_writes_the_current(machines):
    vps = machines["serveur"]
    assert text(vps, "/projects/jardin/current", "x").status_code == 404
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    refused = text(vps, "/projects/jardin/current", "Cap", by="jardin ui")
    assert refused.status_code == 403 and "jardin coo" in refused.json()["detail"]
    assert text(vps, "/projects/jardin/current", "Cap", by="JARDIN COO").status_code == 200
    assert found(vps, "/projects/jardin/current")["body"] == "Cap"
    assert found(vps, "/projects/jardin")["current"] == 1
    assert text(vps, "/projects/jardin/current", "é" * 8001, 1, by="jardin coo").status_code == 422
    seen = found(vps, "/projects")["seq"]
    assert vps.call("GET", f"/projects?since={seen}").status_code == 304
