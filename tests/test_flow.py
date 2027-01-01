"""Ce qui circule entre les agents : des tâches et des messages, comptés dans leur sens, sans un mot de leur texte."""
import psycopg
from test_equipe import as_person
from test_team import card
from test_threads import on, start


def flow(client, **asked):
    return client.get("/api/flow", params=asked, headers=as_person())


def test_messages_are_counted_from_one_to_the_other(app_client, machines, database):
    vps = machines["serveur"]
    for name in ("yah cto", "yah client", "yah ui"):
        card(vps, name)
    one = start(vps, "yah client", text="un secret")["id"]
    assert on(vps, one, "/messages", role="yah client", text="une question").status_code == 201
    assert on(vps, one, "/close", role="yah client", status="faite", result="fait").status_code == 200
    start(vps, "yah ui", kind="info")
    start(vps, "personne", role="yah ui")
    start(vps, {"all": True}, kind="info")
    start(vps, "yah cto", text=None)
    answer = flow(app_client)
    found = answer.json()
    assert {(each["sender"], each["to"]): each["messages"] for each in found["exchanges"]} == {
        ("yah cto", "yah client"): 1, ("yah client", "yah cto"): 2, ("yah cto", "yah ui"): 1, ("yah ui", None): 1}
    assert {each["name"]: (each["open"], each["done"]) for each in found["loads"]} == {"yah client": (0, 1), "yah cto": (1, 0)}
    assert "secret" not in answer.text and "Sujet" not in answer.text
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute("UPDATE thread_messages SET at = at - interval '3 days'")
    assert flow(app_client, days=1).json()["exchanges"] == [] and len(flow(app_client, days=7).json()["exchanges"]) == 4
    assert flow(app_client, days=31).status_code == 422 and app_client.get("/api/flow").status_code == 401
