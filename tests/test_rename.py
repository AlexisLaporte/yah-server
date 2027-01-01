"""Renommer un rôle : son nom change, tout le reste le suit, et ses anciens noms mènent toujours à lui."""
import pytest

from conftest import actor, based_on, found, project, quoted, seat, sid, text
from test_manage import as_person, get, post
from test_sessions import publish, session
from test_tools import ask, created, said


@pytest.fixture
def crew(machines):
    laptop = machines["portable"]
    seat(laptop, "harness", "yah cto")
    seat(laptop, "harness", "yah client", boss="yah cto")
    assert text(laptop, "/actors/yah%20client/card", "# yah client\nRôle : tu tiens le mod.\n").status_code == 200
    return machines


def rename(machine, old: str, new: str, **fields):
    return actor(machine, old, name=new, **fields)


def header(machine, number: int) -> dict:
    rows = machine.call("GET", "/threads?since=1&limit=500").json()["threads"]
    return next(one for one in rows if one["id"] == number)


def views(machine, role: str) -> dict:
    return {name: [one["id"] for one in rows] for name, rows in found(machine, f"/actors/{quoted(role)}/views").items()
            if isinstance(rows, list)}


def test_everything_follows_the_role(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    own = created(laptop, "yah client")
    said(laptop, "send", kind="demande", to="yah client", subject="Lire la page", message="Lis-la.")
    before = views(laptop, "yah client")
    seq = found(laptop, "/actors")["seq"]
    mark = laptop.call("GET", "/threads?since=0", role="yah client", session=sid()).json()
    done = rename(laptop, "yah client", "mod dev")
    assert done.status_code == 200, done.text
    one = done.json()
    assert (one["name"], one["formerNames"], one["group"], one["manager"], one["version"]) == ("mod dev", ["yah client"], "harness", "yah cto", 2)
    # L'ancien nom et le nouveau mènent au même rôle, avec les mêmes demandes dans le même ordre.
    assert found(vps, "/actors/yah%20client") == found(vps, "/actors/mod%20dev")
    assert views(laptop, "mod dev") == views(laptop, "yah client") == before
    assert before["now"] == [own] or own in before["now"]
    assert [row["name"] for row in found(laptop, f"/actors?since={seq}")["actors"]] == ["mod dev"]
    # Les fils portent le nouveau nom, et la relève les rapporte.
    assert header(laptop, own)["assignee"] == "mod dev"
    moved = laptop.call("GET", f"/threads?since={mark['seq']}", role="yah client", session=sid())
    assert moved.status_code == 200 and own in [row["id"] for row in moved.json()["threads"]]
    # La fiche est la même, sous son nouveau nom, titre compris.
    card = found(laptop, "/actors/mod%20dev/card")
    assert card["role"] == "mod dev" and card["body"] == "# mod dev\nRôle : tu tiens le mod.\n"
    assert [row["name"] for row in found(laptop, "/actors/mod%20dev/history")["versions"]] == ["mod dev", "yah client"]


def test_a_session_still_signs_with_the_old_name(crew):
    laptop = crew["portable"]
    rename(laptop, "yah client", "mod dev")
    publish(laptop, session("yah client"))
    (only,) = found(laptop, "/sessions")["machines"]
    assert only["sessions"][0]["role"] == "mod dev"
    roles = {one["role"]: one for group in found(laptop, "/team")["groups"] for one in group["roles"]}
    assert roles["mod dev"]["formerNames"] == ["yah client"] and roles["yah cto"]["formerNames"] == []
    assert "yah client" not in roles and len(roles["mod dev"]["open"]) == 1
    number = created(laptop, "yah client")
    assert header(laptop, number)["author"] == "mod dev"
    assert number in views(laptop, "mod dev")["now"]
    assert "mod dev" in said(laptop, "send", kind="demande", to="Yah Client", subject="Relire", message="Relis.")
    assert "mod dev" in said(laptop, "role", search="mod") and "mod dev" in said(laptop, "role", etat="yah client")


def test_a_name_leads_to_one_role_only(crew):
    laptop = crew["portable"]
    assert rename(laptop, "yah client", "Yah CTO").status_code == 409
    assert rename(laptop, "yah client", "personne").status_code == 409
    assert rename(laptop, "yah client", "mod dev").status_code == 200
    taken = rename(laptop, "yah cto", "yah client")
    assert taken.status_code == 409 and "s'est appelé" in taken.json()["detail"]
    whole = {"group": "harness", "manager": None, "status": "active"}
    created_again = laptop.call("PUT", "/actors/yah%20client", role="x", session=sid(), headers=based_on(None), json=whole)
    assert created_again.status_code == 409 and "ancien nom" in created_again.json()["detail"]
    # Deux renommages de suite, puis le retour au premier nom.
    assert rename(laptop, "mod dev", "extension").json()["formerNames"] == ["yah client", "mod dev"]
    back = rename(laptop, "mod dev", "yah client").json()
    assert (back["name"], back["formerNames"]) == ("yah client", ["mod dev", "extension"])


def test_an_open_session_with_an_old_mod_holds_the_new_name_back(crew):
    laptop = crew["portable"]
    publish(laptop, session("yah cto", mod="0.90.0"), session("yah client", mod="0.91.0"), session("vieux", closed=True))
    held = rename(laptop, "yah client", "mod dev")
    assert held.status_code == 409 and "« yah cto » (portable)" in held.json()["detail"] and "vieux" not in held.json()["detail"]
    publish(laptop, session("yah cto", mod="0.91.0"), session("yah client", mod="1.0.0"), session(None, name="essai"))
    assert rename(laptop, "yah client", "mod dev").status_code == 200


def test_a_manager_keeps_its_roles_and_its_rights(crew):
    laptop = crew["portable"]
    seq = found(laptop, "/actors")["seq"]
    assert rename(laptop, "yah cto", "yah lead").json()["manages"]
    assert {row["name"]: row["manager"] for row in found(laptop, f"/actors?since={seq}")["actors"]} == {
        "yah lead": "chief alpha", "yah client": "yah lead"}
    assert actor(laptop, "yah client", manager="yah cto").json()["manager"] == "yah lead"
    assert text(laptop, "/projects/harness/current", "# En cours\n", by="yah cto").status_code == 200


def test_an_archived_role_keeps_its_name_and_a_moved_one_takes_both(crew):
    laptop = crew["portable"]
    project(laptop, "vitrail")
    both = rename(laptop, "yah client", "mod dev", group="vitrail").json()
    assert (both["name"], both["group"]) == ("mod dev", "vitrail")
    assert found(laptop, "/actors/yah%20client/card")["body"] == "# mod dev\nRôle : tu tiens le mod.\n"
    assert actor(laptop, "mod dev", status="archived").status_code == 200
    assert rename(laptop, "mod dev", "autre").status_code == 422


def test_the_tool_asks_the_person_and_names_the_texts_to_correct(crew):
    laptop = crew["portable"]
    text(laptop, "/projects/harness/brief", "# harness\nyah client tient le mod, pas yah clients.\n")
    asked = ask(laptop, "role", rename="yah client", new_name="mod dev")
    assert asked.status_code == 409 and asked.json()["detail"]["options"] == ["Renommer", "Annuler"]
    assert found(laptop, "/actors/yah%20client")["name"] == "yah client"
    done = ask(laptop, "role", confirmed=True, rename="yah client", new_name="mod dev").json()["text"]
    assert "renommé « mod dev »" in done and "« harness/brief »" in done and "« mod dev »" in done
    said(laptop, "role", edit="harness/brief", old_text="yah client tient", new_text="mod dev tient")
    page = get(laptop.client, "/role/mod%20dev")
    assert "Anciens noms, qui mènent toujours ici : yah client." in page and "citent encore" not in page


def test_a_title_of_its_own_stays(crew):
    laptop = crew["portable"]
    body = "# yah client, le mod\nRôle : tu tiens le mod.\n"
    version = found(laptop, "/actors/yah%20client/card")["version"]
    assert text(laptop, "/actors/yah%20client/card", body, version=version).status_code == 200
    assert rename(laptop, "yah client", "mod dev").status_code == 200
    assert found(laptop, "/actors/mod%20dev/card")["body"] == body


def test_a_new_name_that_holds_the_old_one_is_not_a_citation(crew):
    laptop = crew["portable"]
    assert rename(laptop, "yah client", "yah client web").status_code == 200
    text(laptop, "/projects/harness/brief", "# harness\nyah client web tient le mod.\n")
    text(laptop, "/actors/yah%20client/card", "# yah client web\nRôle : tu tiens le mod.\n",
         version=found(laptop, "/actors/yah%20client/card")["version"])
    assert "citent encore" not in get(laptop.client, "/role/yah%20client%20web")


def test_the_person_renames_from_the_page(crew):
    laptop = crew["portable"]
    client = laptop.client
    assert "Renommer cet agent" in get(client, "/role/yah%20client")
    text(laptop, "/projects/harness/brief", "# harness\nyah client tient le mod.\n")
    assert post(client, "/role/yah%20client/nom", version=1, name="").status_code == 422
    assert post(client, "/role/yah%20client/nom", version=1, name="yah cto").status_code == 409
    done = post(client, "/role/yah%20client/nom", version=1, name="mod dev")
    assert done.status_code == 303 and done.headers["location"].endswith("/role/mod%20dev?ok=nom")
    page = get(client, "/role/yah%20client")
    assert "<h1>mod dev</h1>" in page and "Brief de harness" in page and "Fiche de mod dev" not in page
    assert "yah client renommé mod dev" in get(client, "/projet/harness")
    assert "tu tiens le mod" in get(client, "/edit/harness/role?name=yah%20client")


def test_the_person_gives_a_long_name_from_the_page(crew):
    client, path = crew["portable"].client, "/role/yah%20cto"
    before = get(client, path)
    assert 'name="long_name" value=""' in before and "Chief" not in before
    done = post(client, f"{path}/nom-long", long_name=" Chief  Technical <Officer> ")
    assert done.status_code == 303 and done.headers["location"].endswith("/role/yah%20cto?ok=nom-long")
    page = get(client, path)
    assert "<h1>yah cto</h1><p" in page and page.count("Chief Technical &lt;Officer&gt;") == 2 and "<Officer>" not in page
    refused = post(client, f"{path}/nom-long", long_name="x" * 81)
    assert refused.status_code == 422 and "80 caractères" in refused.text
    assert post(client, f"{path}/nom-long").status_code == 400
    assert "Chief Technical" in get(client, path)
    assert client.post(f"{path}/nom-long", data={"long_name": "x"}, headers={**as_person(), "Origin": "https://ailleurs.example"}).status_code == 403
    assert post(client, f"{path}/nom-long", long_name="").status_code == 303
    assert "Chief" not in get(client, path)


def test_the_card_of_a_group_still_counts_its_tasks(crew):
    laptop = crew["portable"]
    created(laptop, "yah client")

    def tasks() -> int:
        return next(one["tasks"] for one in laptop.client.get("/api/team", headers=as_person()).json()["projects"] if one["name"] == "harness")
    assert tasks() == 1
    assert rename(laptop, "yah client", "mod dev").status_code == 200
    assert tasks() == 1
