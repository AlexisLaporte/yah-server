"""Les sessions que publie chaque machine : lues par toutes, chacune à la machine qui l'a publiée."""
import time

import psycopg

from conftest import sid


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
