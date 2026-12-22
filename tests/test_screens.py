"""La copie d'écran d'une session : seulement pendant que la personne la regarde, et pour elle seule."""
from test_equipe import as_person
from test_sessions import publish, session
from yah.screens import MASK, WATCH_S, Screens, masked


def test_a_screen_is_taken_only_while_she_looks(app_client, machines):
    vps, portable = machines["serveur"], machines["portable"]
    shown, hidden = session("yah cto", terminal={"kind": "tmux", "session": "yah cto"}), session("yah client")
    publish(vps, shown, hidden)
    route, page = f"/machines/serveur/screens/{shown['sid']}", f"/ecran/{shown['sid']}"
    assert vps.call("GET", "/machines/serveur/screens").json() == {"watched": []}
    assert vps.call("PUT", route, json={"text": "x"}).status_code == 409
    first = app_client.get(page, headers=as_person())
    assert first.status_code == 200 and "quelques secondes" in first.text and 'http-equiv="refresh"' in first.text
    assert vps.call("GET", "/machines/serveur/screens").json() == {"watched": [shown["sid"]]}
    assert vps.call("PUT", route, json={"text": "$ ls <b>\nghp_" + "a" * 36}).status_code == 204
    text = app_client.get(page, headers=as_person()).text
    assert "$ ls &lt;b&gt;" in text and MASK in text and "ghp_" not in text
    # Une autre machine ne la voit ni ne l'écrit ; aucune machine ne lit la page.
    assert portable.call("GET", "/machines/serveur/screens").status_code == 403
    assert portable.call("PUT", route, json={"text": "x"}).status_code == 403
    assert portable.call("PUT", route.replace("serveur", "portable"), json={"text": "x"}).status_code == 409
    assert vps.call("GET", page).status_code == 403 and app_client.get(page).status_code == 401
    # Sans terminal connu, ou fermée : rien à copier. Une page oubliée s'arrête.
    assert app_client.get(f"/ecran/{hidden['sid']}", headers=as_person()).status_code == 404
    over = app_client.get(f"{page}?depuis=1", headers=as_person()).text
    assert "Reprendre" in over and 'http-equiv="refresh"' not in over


def test_nothing_is_kept_once_the_page_is_closed():
    now = [0.0]
    screens = Screens(clock=lambda: now[0])
    screens.watch("s", "serveur")
    assert screens.put("s", "serveur", "écran") and screens.watch("s", "serveur").text == "écran"
    now[0] += WATCH_S + 1
    assert screens.watched("serveur") == [] and screens.kept == {} and not screens.put("s", "serveur", "x")
    assert screens.watch("s", "serveur").text is None


def test_known_secrets_are_masked():
    for secret in ("sk-ant-api03-" + "a" * 40, "yah_" + "b" * 43, "Bearer " + "c" * 30, "postgres://yah:motdepasse@db/yah",
                   "PASSWORD=motdepasse", "eyJhbGciOiJI.eyJzdWIiOiIx.c2ln", "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"):
        said = masked(f"avant {secret} après")
        assert MASK in said and said.startswith("avant") and said.endswith("après"), said
        assert "motdepasse" not in said and "abc" not in said
    plain = "3 tests passés · tâche-suivante · https://github.com/a/b"
    assert masked(plain) == plain
