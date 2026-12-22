from conftest import found, seat, sid

ME = sid()


def batch(machine, writes, role="jardin coo"):
    return machine.call("POST", "/batch", role=role, session=ME, json={"writes": writes})


def card(name, body, version=0, group="jardin"):
    return {"group": group, "kind": "role", "name": name, "body": body, "version": version}


def of_group(kind, body, version=0):
    return {"group": "jardin", "kind": kind, "body": body, "version": version}


def test_batch_writes_all_texts_in_one_go(machines):
    portable = machines["portable"]
    seat(portable, "jardin", "jardin ui", boss="jardin coo")
    answer = batch(portable, [of_group("current", "Cap"), card("jardin ui", "# jardin ui"), of_group("brief", "Le but."),
                              card("jardin coo", "# jardin coo")])
    assert answer.status_code == 200, answer.text
    assert [(one["kind"], one.get("role"), one["version"]) for one in answer.json()["written"]] == [
        ("chantier", None, 1), ("role", "jardin ui", 1), ("brief", None, 1), ("role", "jardin coo", 1)]
    project = found(portable, "/projects/jardin")
    assert (project["brief"], project["current"]) == (1, 1)


def test_one_stale_version_refuses_the_whole_batch(machines):
    portable = machines["portable"]
    seat(portable, "jardin", "jardin ui", boss="jardin coo")
    assert batch(portable, [card("jardin coo", "# a"), card("jardin ui", "# b")]).status_code == 200
    answer = batch(portable, [card("jardin coo", "# a2", 1), card("jardin ui", "# b2", 0)])
    assert answer.status_code == 412
    assert answer.json()["detail"].startswith("écriture 2 (jardin/role/jardin ui)")
    assert found(portable, "/actors/jardin%20coo/card")["body"] == "# a"


def test_batch_keeps_every_rule_of_a_single_write(machines):
    portable = machines["portable"]
    seat(portable, "jardin", "jardin ui", boss="jardin coo")
    not_manager = batch(portable, [of_group("current", "x")], role="jardin ui")
    assert not_manager.status_code == 403 and "écriture 1" in not_manager.json()["detail"]
    assert batch(portable, [card("jardin ui", "-----BEGIN PRIVATE KEY-----\nabc")]).status_code == 422
    assert batch(portable, [card("jardin ui", "# jardin ui")], role=None).status_code == 400
    assert batch(portable, [card("inconnu", "# inconnu")]).status_code == 404
    assert batch(portable, [{**of_group("file", "x"), "name": "run.sh"}]).status_code == 422
    for unread in (of_group("brief", None, 1), card("jardin ui", None, 1), of_group("description", "x")):
        assert batch(portable, [unread]).status_code == 422, unread


def test_batch_refuses_the_same_text_twice_and_missing_names(machines):
    portable = machines["portable"]
    twice = batch(portable, [card("jardin ui", "# a"), card("JARDIN UI", "# b")])
    assert twice.status_code == 422 and "deux fois" in twice.json()["detail"]
    assert batch(portable, [of_group("role", "x")]).status_code == 422
    assert batch(portable, [{**of_group("brief", "x"), "name": "x"}]).status_code == 422
    assert batch(portable, []).status_code == 422
