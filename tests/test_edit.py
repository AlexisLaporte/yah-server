"""La page d'édition, pour une personne connectée par Cloudflare Access."""
from test_threads import crew, on, start  # noqa: F401 (fixture)
from conftest import ORIGIN, actor, assertion, seat, text


def as_person(email="camille@exemple.fr", origin=ORIGIN):
    headers = {"Cf-Access-Jwt-Assertion": assertion(email=email, sub="u-1")}
    if origin:
        headers["Origin"] = origin
    return headers


def seed(portable):
    seat(portable, "jardin", "jardin ui", boss="jardin coo")
    assert text(portable, "/actors/jardin%20ui/card", "# jardin ui\n<b>gras</b> & co").status_code == 200
    assert text(portable, "/projects/jardin/brief", "Le but.").status_code == 200


def test_index_lists_texts_and_escapes_them(app_client, machines):
    seed(machines["portable"])
    answer = app_client.get("/edit", headers=as_person())
    assert answer.status_code == 200
    assert 'href="/projet/jardin"' in answer.text and "/edit/jardin/role?name=jardin%20ui" in answer.text
    assert "frame-ancestors 'none'" in answer.headers["Content-Security-Policy"]
    # Sous « no-referrer », un navigateur envoie « Origin: null » avec un formulaire : same_origin le refuse.
    assert answer.headers["Referrer-Policy"] == "same-origin"
    shown = app_client.get("/edit/jardin/role?name=jardin%20ui", headers=as_person())
    assert "&lt;b&gt;gras&lt;/b&gt; &amp; co" in shown.text and "<b>gras</b>" not in shown.text
    assert 'name="version" value="1"' in shown.text


def test_person_saves_a_new_version_signed_with_her_name(app_client, machines):
    portable = machines["portable"]
    seed(portable)
    saved = app_client.post("/edit/jardin/role?name=jardin%20ui", headers=as_person(), follow_redirects=False,
                            content="version=1&body=%23+jardin+ui%0D%0Anouveau", )
    assert saved.status_code == 303 and saved.headers["location"].endswith("saved=2")
    read = portable.call("GET", "/actors/jardin%20ui/card").json()
    assert read["body"] == "# jardin ui\nnouveau"
    assert (read["author"]["machine"], read["author"]["role"], read["author"]["session"]) == ("navigateur", "Camille", "u-1")


def test_stale_version_and_rules_are_shown_not_written(app_client, machines):
    seed(machines["portable"])
    stale = app_client.post("/edit/jardin/role?name=jardin%20ui", headers=as_person(), content="version=0&body=x")
    assert stale.status_code == 412 and "a changé dans yah" in stale.text
    assert 'name="version" value="1"' in stale.text and "\nx</textarea>" in stale.text
    # La personne est manager de tous les groupes, même d'un groupe sans manager.
    chantier = app_client.post("/edit/jardin/chantier", headers=as_person(), content="version=0&body=x",
                               follow_redirects=False)
    assert chantier.status_code == 303
    assert machines["portable"].call("GET", "/projects/jardin/current").json()["body"] == "x"
    brief = app_client.post("/edit/jardin/brief", headers=as_person(), content="version=1&body=Le+cap.",
                            follow_redirects=False)
    assert brief.status_code == 303, brief.text
    secret = app_client.post("/edit/jardin/role?name=jardin%20ui", headers=as_person(),
                             content="version=1&body=-----BEGIN+PRIVATE+KEY-----")
    assert secret.status_code == 422


def test_only_declared_people_from_the_same_origin(app_client, machines):
    seed(machines["portable"])
    assert app_client.get("/edit", headers=as_person(email="autre@exemple.fr")).status_code == 403
    assert app_client.get("/edit").status_code == 401
    service = {"Cf-Access-Jwt-Assertion": assertion()}
    assert app_client.get("/edit", headers=service).status_code == 403
    forged = app_client.post("/edit/jardin/role?name=jardin%20ui", headers=as_person(origin="https://mechant.example"),
                             content="version=1&body=x")
    assert forged.status_code == 403
    no_origin = app_client.post("/edit/jardin/role?name=jardin%20ui", headers=as_person(origin=None),
                                content="version=1&body=x")
    assert no_origin.status_code == 403
    assert machines["portable"].call("GET", "/actors/jardin%20ui/card").json()["version"] == 1


def test_the_api_stays_closed_to_a_person(app_client, machines):
    seed(machines["portable"])
    assert app_client.get("/actors/jardin%20ui/card", headers=as_person()).status_code == 401


def test_search_history_and_old_versions(app_client, machines):
    portable = machines["portable"]
    seed(portable)
    text(portable, "/actors/jardin%20ui/card", "# jardin ui\nv2", 1)
    found = app_client.get("/edit?q=V2", headers=as_person())
    assert "1 texte pour" in found.text and "jardin ui" in found.text
    assert "Aucun texte ne correspond" in app_client.get("/edit?q=introuvable", headers=as_person()).text
    page = app_client.get("/edit/jardin/role?name=jardin%20ui", headers=as_person())
    assert "Historique" in page.text and "/edit/jardin/role?name=jardin%20ui&amp;v=1" in page.text
    old = app_client.get("/edit/jardin/role?name=jardin%20ui&v=1", headers=as_person())
    assert "readonly" in old.text and "&lt;b&gt;gras" in old.text and "<form method=\"post\"" not in old.text
    assert app_client.get("/edit/jardin/role?name=jardin%20ui&v=9", headers=as_person()).status_code == 404


def test_only_the_live_texts_are_listed(app_client, machines):
    portable = machines["portable"]
    seed(portable)
    index = app_client.get("/edit", headers=as_person()).text
    assert "/edit/jardin/brief" in index and "jardin%20ui" in index
    assert app_client.get("/edit/jardin/description", headers=as_person()).status_code == 404
    assert actor(portable, "jardin ui", status="archived").status_code == 200
    assert "jardin%20ui" not in app_client.get("/edit", headers=as_person()).text


def test_the_search_finds_open_tasks_by_words_or_last_digits(app_client, crew):
    laptop = crew["portable"]
    wanted = start(laptop, "yah client", subject="Retirer la traduction de « l'étape « À faire » » du calcul")["id"]
    other = start(laptop, "yah client", subject="Relire la page")["id"]
    closed = start(laptop, "yah client", subject="Traduction finie")["id"]
    assert on(laptop, closed, "/close", role="yah client", status="faite", result="ok").status_code == 200

    def search(q):
        return app_client.get("/edit", params={"q": q}, headers=as_person()).text
    # Tel que la personne l'écrit : une partie du sujet, sans accent, la fin du numéro, un rôle et la fin du numéro.
    for q in ("Retirer la traduction de « l'étape", "etape a faire", str(wanted)[-3:], f"yah client {wanted}"):
        page = search(q)
        assert f'href="/demande/{wanted}"' in page and f'href="/demande/{other}"' not in page, q
    page = search("traduction")
    assert f"/demande/{closed}" not in page and "/historique?voir=tout&amp;q=traduction" in page
    assert "Aucune tâche ouverte ne correspond" in search("introuvable")
    assert "<script>" not in search("<script>alert(1)</script>")
