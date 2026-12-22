"""GET /texts : les textes que chaque machine recopie, sans l'organigramme."""
from conftest import actor, based_on, found, project, seat, sid, text


def test_a_changed_text_is_carried_once_under_its_own_name(machines):
    portable, vps = machines["portable"], machines["serveur"]
    assert portable.call("GET", "/texts").status_code == 304
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    assert text(vps, "/projects/jardin/brief", "# jardin\n- livrer\n").status_code == 200
    assert text(vps, "/actors/jardin%20ui/card", "# jardin ui").status_code == 200
    first = found(portable, "/texts?since=0")
    assert [{k: v for k, v in one.items() if k not in ("seq", "at", "author")} for one in first["texts"]] == [
        {"kind": "brief", "group": "jardin", "version": 1, "body": "# jardin\n- livrer\n"},
        {"kind": "card", "role": "jardin ui", "version": 1, "body": "# jardin ui"}]
    assert first["texts"][0]["author"]["machine"] == "serveur" and first["more"] is False
    assert portable.call("GET", f"/texts?since={first['seq']}").status_code == 304
    current = vps.call("PUT", "/projects/jardin/current", role="jardin coo", session=sid(), headers=based_on(None),
                       json={"body": "Cap : livrer"})
    assert current.status_code == 200, current.text
    (one,) = found(portable, f"/texts?since={first['seq']}")["texts"]
    assert (one["kind"], one["group"], one["body"]) == ("current", "jardin", "Cap : livrer")


def test_a_role_that_moves_or_is_archived_keeps_one_card(machines):
    vps = machines["serveur"]
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    assert project(vps, "verger").status_code == 200
    assert text(vps, "/actors/jardin%20ui/card", "# jardin ui").status_code == 200
    assert actor(vps, "jardin ui", group="verger", manager=None).status_code == 200
    (moved,) = found(vps, "/texts")["texts"]
    assert (moved["role"], moved["body"]) == ("jardin ui", "# jardin ui")
    assert actor(vps, "jardin ui", status="archived").status_code == 200
    assert found(vps, "/texts")["texts"] == [moved]
    assert found(vps, "/actors/jardin%20ui")["card"] == moved["version"]


def test_the_texts_come_in_pages(machines):
    vps = machines["serveur"]
    seat(vps, "jardin", "a", "b", "c", boss="jardin coo")
    for name in "abc":
        assert text(vps, f"/actors/{name}/card", f"# {name}").status_code == 200
    page = found(vps, "/texts?limit=2")
    assert [one["role"] for one in page["texts"]] == ["a", "b"] and page["more"] is True
    rest = found(vps, f"/texts?limit=2&since={page['seq']}")
    assert [one["role"] for one in rest["texts"]] == ["c"] and rest["more"] is False
