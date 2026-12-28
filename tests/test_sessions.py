"""Les sessions que publie chaque machine : lues par toutes, chacune à la machine qui l'a publiée."""
import time

import psycopg

from conftest import actor, seat, sid


def now() -> int:
    return int(time.time() * 1000)


def session(role=None, closed=False, typed=0, **extra):
    one = {"sid": sid(), "role": role, "name": role, "group": "harness", "state": "idle",
           "at": now(), "typedAt": typed or None, "closedAt": now() if closed else None}
    return {**one, **extra}


def publish(machine, *sessions):
    answer = machine.call("PUT", f"/machines/{machine.name}/sessions", json={"sessions": list(sessions)})
    assert answer.status_code == 200, answer.text
    return answer


def test_sessions_are_published_and_read_by_all(machines):
    portable, vps = machines["portable"], machines["serveur"]
    cloud = session("yah cloud")
    publish(vps, cloud)
    seen = portable.call("GET", "/sessions").json()
    (only,) = seen["machines"]
    assert only["machine"] == "serveur" and only["sessions"][0]["sid"] == cloud["sid"] and only["sessions"][0]["open"]
    assert portable.call("GET", f"/sessions?since={seen['seq']}").status_code == 304


def test_a_machine_publishes_up_to_a_thousand_sessions(machines):
    laptop = machines["portable"]
    many = [session(closed=True) for _ in range(1001)]
    publish(laptop, *many[:1000])
    assert laptop.call("PUT", "/machines/portable/sessions", json={"sessions": many}).status_code == 422


def test_a_machine_publishes_only_its_own_sessions(machines):
    answer = machines["portable"].call("PUT", "/machines/serveur/sessions", json={"sessions": []})
    assert answer.status_code == 403


def test_session_fields_are_checked(machines):
    vps = machines["serveur"]
    for bad in ({"cwd": "data"}, {"window": 3}, {"inbox": 1}, {"visible": True}, {"role": "« faux »"}, {"sid": "abc"}, {"state": "dort"}):
        answer = vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [{**session("r"), **bad}]})
        assert answer.status_code == 422, bad


def test_a_session_belongs_to_the_first_machine_that_publishes_it(machines):
    portable, vps = machines["portable"], machines["serveur"]
    mine = session("yah client")
    publish(portable, mine)
    assert vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [mine]}).status_code == 409
    # Une autre machine n'écrit pas en son nom : son identifiant est public.
    forged = vps.call("POST", "/threads", role="yah client", session=mine["sid"], json={
        "kind": "demande", "to": {"actor": "personne"}, "subject": "Accord ?", "text": "x"})
    assert forged.status_code == 403 and "autre machine" in forged.json()["detail"]


def test_stale_machine_sessions_are_not_open(machines, database):
    portable, vps = machines["portable"], machines["serveur"]
    publish(vps, session("yah cto"))
    publish(portable, session("yah client"))
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE session_snapshots SET published_at = now() - interval '10 minutes' WHERE machine = 'serveur'")
    opened = {one["role"]: one["open"] for m in portable.call("GET", "/sessions").json()["machines"] for one in m["sessions"]}
    assert opened == {"yah cto": False, "yah client": True}


def test_a_role_left_for_another_is_told_a_renamed_one_is_not(machines):
    laptop, vps = machines["portable"], machines["serveur"]
    seat(vps, "harness", "yah client", "yah docs")
    left = lambda: [(one["role"], one["machine"], one["sid"]) for one in laptop.call("GET", "/sessions").json()["departures"]]
    mine, other = session("yah client", mod="0.91.0"), session("yah docs", mod="0.91.0")
    publish(vps, mine, other)
    publish(vps, mine)  # une session sortie de la liste n'est pas partie du rôle
    assert left() == []
    assert actor(vps, "yah client", name="mod dev").status_code == 200
    publish(vps, {**mine, "role": "mod dev"})
    assert left() == []
    before = now()
    publish(vps, {**mine, "role": "yah docs"})
    assert left() == [("mod dev", "serveur", mine["sid"])]
    assert abs(laptop.call("GET", "/sessions").json()["departures"][0]["at"] - before) < 60_000
    publish(vps, mine | {"role": None})
    assert [role for role, _, _ in left()] == ["mod dev", "yah docs"]
    assert actor(vps, "yah docs", status="archived").status_code == 200
    assert [role for role, _, _ in left()] == ["mod dev"]


def test_no_machine_departs_a_role_reserved_to_another_even_by_its_former_name(machines, database):
    laptop, vps = machines["portable"], machines["serveur"]
    seat(vps, "harness", "yah client", "yah docs")
    assert actor(vps, "yah client", name="mod dev").status_code == 200
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO group_reservations (group_name, machine) VALUES ('harness', 'serveur')")
    left = lambda: [one["role"] for one in vps.call("GET", "/sessions").json()["departures"]]
    for name in ("mod dev", "yah client"):
        forged = session(name)
        publish(laptop, forged)
        publish(laptop, forged | {"role": None})
        assert left() == [], name
        assert laptop.call("POST", "/threads", role=name, session=sid(), json={
            "kind": "demande", "to": {"actor": "yah docs"}, "subject": "Faux", "text": "x"}).status_code == 403, name
    mine = session("mod dev")
    publish(vps, mine)
    publish(vps, mine | {"role": None})
    assert left() == ["mod dev"]
