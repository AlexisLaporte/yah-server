"""Gérer les projets et les rôles depuis le site : créer, déplacer, archiver d'un geste, rouvrir."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg

from conftest import ORIGIN, actor, assertion, found, project, quoted, seat, text
from test_sessions import now, publish, session
from test_threads import on, start, views


def as_person(origin=ORIGIN):
    return {"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr", sub="u-1"), "Origin": origin}


def get(client, path, status=200):
    answer = client.get(path, headers=as_person())
    assert answer.status_code == status, answer.text
    return answer.text


def post(client, path, origin=ORIGIN, **fields):
    return client.post(path, headers=as_person(origin), data=fields, follow_redirects=False)


def stamp(page: str) -> str:
    return re.search(r'name="stamp" value="([^"]+)"', page).group(1)


def state(machine, role):
    now = found(machine, f"/actors/{quoted(role)}")
    return now["status"], now["group"], now["manager"]


def small_team(machine):
    """vitrine : cto, et dev sous lui, et seo sous dev."""
    seat(machine, "vitrine", "vitrine dev", boss="vitrine cto")
    assert actor(machine, "vitrine seo", group="vitrine", manager="vitrine dev").status_code == 200


def listed(client):
    """Les projets actifs que montre l'accueil, et leurs rôles."""
    team = client.get("/api/team", headers=as_person()).json()
    return {one["name"]: [role["name"] for role in one["roles"]] for one in team["projects"]}


def test_a_project_is_archived_with_its_roles_then_reopened(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert text(vps, "/actors/vitrine%20dev/card", "# vitrine dev").status_code == 200
    assert actor(vps, "vitrine seo", status="archived").status_code == 200
    page = get(app_client, "/projet/vitrine/archiver")
    assert "Archiver le groupe et ses 2 agents" in page and "vitrine seo" not in page
    done = post(app_client, "/projet/vitrine/archiver", stamp=stamp(page))
    assert done.status_code == 303 and done.headers["location"] == "/archives?ok=archive"
    now = found(vps, "/projects/vitrine")
    assert now["status"] == "archived" and now["author"] == {
        "machine": "navigateur", "role": "Camille", "session": "u-1", "surface": None}
    assert state(vps, "vitrine cto") == ("archived", "vitrine", None)
    assert state(vps, "vitrine dev") == ("archived", "vitrine", "vitrine cto")
    assert 'href="/projet/vitrine"' in get(app_client, "/archives?ok=archive")
    assert "vitrine" not in listed(app_client)
    # Les rôles archivés du même geste sont cochés d'avance, pas celui qui l'était déjà.
    page = get(app_client, "/projet/vitrine")
    assert 'value="vitrine cto" checked' in page and 'value="vitrine dev" checked' in page
    assert 'value="vitrine seo">' in page and "archivé avant le groupe" in page
    # Un rôle sans son manager ne se rouvre pas, et rien n'est changé à moitié.
    lone = post(app_client, "/projet/vitrine/rouvrir", version=now["version"], role=["vitrine dev"])
    assert lone.status_code == 409 and "vitrine cto" in lone.text
    assert found(vps, "/projects/vitrine")["status"] == "archived"
    back = post(app_client, "/projet/vitrine/rouvrir", version=now["version"], role=["vitrine dev", "vitrine cto"])
    assert back.status_code == 303
    assert state(vps, "vitrine dev") == ("active", "vitrine", "vitrine cto")
    assert state(vps, "vitrine seo")[0] == "archived"
    assert found(vps, "/actors/vitrine%20dev/card")["body"] == "# vitrine dev"
    assert "Groupe rouvert" in get(app_client, "/projet/vitrine")


def test_an_archive_answers_only_for_what_the_page_showed(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    seen = stamp(get(app_client, "/projet/vitrine/archiver"))
    assert actor(vps, "vitrine contenu", group="vitrine", manager="vitrine cto").status_code == 200
    late = post(app_client, "/projet/vitrine/archiver", stamp=seen)
    assert late.status_code == 412 and "vitrine contenu" in late.text
    assert state(vps, "vitrine dev")[0] == "active"


def test_active_sessions_and_outside_roles_block_an_archive(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    seen = stamp(get(app_client, "/projet/vitrine/archiver"))
    publish(vps, session("vitrine dev", state="working", terminal={"kind": "tmux", "session": "vitrine dev"}))
    page = get(app_client, "/projet/vitrine/archiver")
    assert "ne peut pas encore être archivé" in page and "tmux attach" in page and 'name="stamp"' not in page
    assert post(app_client, "/projet/vitrine/archiver", stamp=seen).status_code == 409
    publish(vps)
    seat(vps, "autre", boss="autre cto")
    assert actor(vps, "autre dev", group="autre", manager="vitrine cto").status_code == 200
    assert "autre dev" in get(app_client, "/projet/vitrine/archiver")
    assert post(app_client, "/projet/vitrine/archiver", stamp=seen).status_code == 409
    assert found(vps, "/projects/vitrine")["status"] == "active"


def test_the_person_archives_a_project_reserved_to_a_machine(app_client, machines, database):
    vps = machines["serveur"]
    small_team(vps)
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO group_reservations (group_name, machine) VALUES ('vitrine', 'serveur')")
    assert actor(machines["portable"], "vitrine seo", status="archived").status_code == 403
    page = get(app_client, "/projet/vitrine/archiver")
    assert post(app_client, "/projet/vitrine/archiver", stamp=stamp(page)).status_code == 303
    assert found(vps, "/projects/vitrine")["status"] == "archived"


def test_a_project_and_a_role_are_created(app_client, machines):
    vps = machines["serveur"]
    assert post(app_client, "/projets/nouveau", name="Vitrine", folder="").status_code == 404
    bad = post(app_client, "/projets/nouveau", name="vitrine", folder="/home/x")
    assert bad.status_code == 422 and 'value="/home/x"' in bad.text
    made = post(app_client, "/projets/nouveau", name="vitrine", folder="/data/vitrine")
    assert made.status_code == 303 and made.headers["location"] == "/projet/vitrine?ok=projet"
    assert found(vps, "/projects/vitrine")["folder"] == "/data/vitrine"
    assert post(app_client, "/projets/nouveau", name="vitrine", folder="").status_code == 412
    assert listed(app_client)["vitrine"] == []
    made = post(app_client, "/projet/vitrine/role", name="vitrine cto", team="")
    assert made.headers["location"] == "/role/vitrine%20cto?ok=role"
    # L'équipe du projet, née avec son premier rôle, est proposée pour le suivant.
    assert 'value="vitrine" selected' in get(app_client, "/projet/vitrine/role")
    assert post(app_client, "/projet/vitrine/role", name="vitrine dev", team="vitrine").status_code == 303
    assert state(vps, "vitrine dev") == ("active", "vitrine", "vitrine cto")
    assert post(app_client, "/projet/vitrine/role", name="Vitrine DEV", team="").status_code == 412
    page = get(app_client, "/projet/vitrine")
    assert page.index("/role/vitrine%20cto") < page.index("/role/vitrine%20dev") and "vitrine dev créé" in page
    folder = post(app_client, "/projet/vitrine/dossier", version=1, folder="")
    assert folder.status_code == 303 and found(vps, "/projects/vitrine")["folder"] is None


def test_a_role_changes_manager_and_project(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert project(vps, "autre").status_code == 200
    page = get(app_client, "/role/vitrine%20dev")
    # Ni son équipe à lui, ni une équipe sous lui n'est proposée.
    choices = page[page.index('id="team"'):page.index("</select>", page.index('id="team"'))]
    assert "chef : vitrine cto" in choices and "vitrine dev" not in choices and "vitrine seo" not in choices
    assert "des agents sont sous lui : vitrine seo" in page
    loop = post(app_client, "/role/vitrine%20dev", version=1, group="vitrine", team="vitrine dev")
    assert loop.status_code == 422 and "cycle" in loop.text
    assert post(app_client, "/role/vitrine%20dev", version=1, group="", team="").status_code == 422
    moved = post(app_client, "/role/vitrine%20dev", version=1, group="autre", team="")
    assert moved.status_code == 303 and state(vps, "vitrine dev") == ("active", "autre", None)
    assert post(app_client, "/role/vitrine%20dev", version=1, group="autre", team="").status_code == 412
    assert "part vers autre" in get(app_client, "/projet/vitrine")
    assert "arrive de vitrine" in get(app_client, "/projet/autre")
    transverse = post(app_client, "/role/vitrine%20seo", version=1, group="_", team="")
    assert transverse.status_code == 303 and state(vps, "vitrine seo") == ("active", None, None)
    assert "/role/vitrine%20seo" in get(app_client, "/projet/_")


def test_a_role_is_archived_and_reopened_from_its_page(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert post(app_client, "/role/vitrine%20seo/archiver", version=1).status_code == 303
    page = get(app_client, "/role/vitrine%20seo")
    assert "Archivé par Camille" in page and "Rouvrir l'agent" in page
    assert "/role/vitrine%20seo" in get(app_client, "/archives")
    assert post(app_client, "/role/vitrine%20seo", version=2, group="vitrine", team="vitrine",
                reopen="1").headers["location"].endswith("ok=rouvert")
    assert state(vps, "vitrine seo") == ("active", "vitrine", "vitrine cto")
    publish(vps, session("vitrine seo"))
    assert "Impossible tant que sa session est active sur serveur" in get(app_client, "/role/vitrine%20seo")
    assert post(app_client, "/role/vitrine%20seo/archiver", version=3).status_code == 409


def test_a_role_page_shows_its_views(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    now_, later = (start(vps, "vitrine dev", role="vitrine dev", subject=f"Tâche <{n}>", text=None, queue=queue)["id"]
                   for n, queue in ((1, "now"), (2, "later")))
    fresh = start(vps, "vitrine dev", role="vitrine cto", subject="Toute neuve")["id"]
    asked = start(vps, "personne", role="vitrine dev", subject="On publie ?")["id"]
    start(vps, "vitrine seo", role="vitrine dev", subject="Relire")
    done = start(vps, "vitrine dev", role="vitrine dev", subject="Finie", text=None)["id"]
    on(vps, done, "/close", "vitrine dev", status="faite", result="abc123")
    start(vps, "vitrine dev", role="vitrine cto", kind="info", subject="Pour info")
    page = app_client.get("/api/roles/vitrine%20dev", headers=as_person()).json()
    said = {name: [(one["subject"], one.get("who"), one.get("said")) for one in page[name]] for name in ("news", "waiting", "closed")}
    assert said["news"] == [("Pour info", "vitrine cto", None)] and said["closed"] == [("Finie", "vitrine dev", "abc123")]
    assert said["waiting"] == [("On publie ?", "personne", None), ("Relire", "vitrine seo", None)]
    assert [one["id"] for one in page["now"]] == [now_, fresh] and [one["id"] for one in page["later"]] == [later]
    assert page["closed"][0]["id"] == done and page["waiting"][0]["id"] == asked and page["stopped"] == []
    # Sa fiche ne les redit pas.
    assert "Pour info" not in get(app_client, "/role/vitrine%20dev")


def test_a_project_page_shows_all_its_demands(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    seat(vps, "autre", boss="autre cto")
    day = datetime.now(ZoneInfo("Europe/Paris")).date()
    start(vps, "vitrine dev", role="vitrine dev", subject="Vieille première", text=None)
    start(vps, "vitrine dev", role="vitrine cto", subject="Pas rangée", blocking=True)
    start(vps, "vitrine seo", role="vitrine seo", subject="Presse", text=None, priority="P1", due=str(day + timedelta(1)),
          ref="https://github.com/a/b/issues/1")
    start(vps, "vitrine seo", role="vitrine seo", subject="Un jour", text=None, queue="later", due=str(day + timedelta(40)))
    start(vps, "personne", role="vitrine cto", subject="On publie ?")
    start(vps, "autre cto", role="vitrine cto", subject="Ailleurs")
    start(vps, "autre cto", role="autre cto", subject="Pas à nous", text=None)
    done = start(vps, "vitrine dev", role="vitrine dev", subject="Finie", text=None)["id"]
    on(vps, done, "/close", "vitrine dev", status="faite", result="abc123")
    page = get(app_client, "/projet/vitrine")
    page = page[page.index('<div class="view view-taches">'):]
    order = ["Ajouter une tâche", "Attendent ta réponse", "On publie ?", "À l'arrêt", "Presse", "urgent", "GitHub ›", "Vieille première", "Relancer", "À faire", "Pas rangée", "À une date", "Un jour",
             "Attendues d&#x27;un autre groupe", "Ailleurs", "Fini récemment", "Finie", "abc123", '<div class="view view-equipe">', "Ajouter un agent",
             '<div class="view view-but">', "Gérer le groupe"]
    at = 0
    for one in order:
        at = page.index(one, at) + len(one)
    assert "Pas à nous" not in page and "/historique" not in page and "P1" not in page
    for _ in range(15):
        on(vps, start(vps, "vitrine dev", role="vitrine dev", text=None)["id"], "/close", "vitrine dev", status="faite", result="x")
    assert 'href="/historique?voir=tout&amp;projet=vitrine"' in get(app_client, "/projet/vitrine")


def test_archiving_gives_open_demands_back(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    seat(vps, "autre", boss="autre cto")
    given = start(vps, "vitrine dev", role="autre cto", subject="Refaire la page")["id"]
    kept = start(vps, "autre cto", role="vitrine dev", subject="Donner un avis")["id"]
    page = get(app_client, "/projet/vitrine/archiver")
    assert "Refaire la page" in page and "Donner un avis" not in page
    # Une demande arrivée depuis n'est pas abandonnée sans avoir été montrée.
    second = start(vps, "vitrine seo", role="autre cto", subject="Arrivée depuis")["id"]
    assert post(app_client, "/projet/vitrine/archiver", stamp=stamp(page)).status_code == 412
    page = get(app_client, "/projet/vitrine/archiver")
    assert post(app_client, "/projet/vitrine/archiver", stamp=stamp(page)).status_code == 303
    assert views(vps, "autre cto")["news"] == [given, second] and views(vps, "autre cto")["now"] == [kept]
    found = vps.call("GET", f"/threads?ids={given},{kept}", role="autre%20cto", session="0" * 8 + "-0000-4000-8000-" + "0" * 12).json()["threads"]
    assert [(one["status"], one["messages"][-1]["text"]) for one in found] == [("abandonnee", "projet archivé"), ("ouverte", "corps")]


def test_only_the_person_from_a_page_of_yah_manages(app_client, machines):
    small_team(machines["serveur"])
    seen = stamp(get(app_client, "/projet/vitrine/archiver"))
    writes = {"/projets/nouveau": {"name": "x"}, "/projet/vitrine/archiver": {"stamp": seen}, "/projet/vitrine/rouvrir": {"version": 1},
              "/projet/vitrine/dossier": {"version": 1}, "/projet/vitrine/role": {"name": "x"}, "/role/vitrine%20dev": {"version": 1},
              "/role/vitrine%20seo/archiver": {"version": 1}}
    for path, fields in writes.items():
        assert post(app_client, path, origin="https://mechant.example", **fields).status_code == 403, path
        assert app_client.post(path, headers={"Origin": ORIGIN}, data=fields).status_code == 401, path
        # Une session, avec son jeton de machine, n'est pas la personne.
        assert machines["serveur"].call("POST", path, headers={"Origin": ORIGIN}, data=fields).status_code == 403, path
    for path in ("/projet/vitrine", "/projets/nouveau", "/projet/vitrine/archiver", "/projet/vitrine/role", "/role/vitrine%20dev", "/archives"):
        assert app_client.get(path).status_code == 401, path
    assert get(app_client, "/projet/inconnu", 404) and get(app_client, "/role/inconnu", 404)


def test_a_role_leads_a_crew_from_its_page(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert post(app_client, "/projet/vitrine/role", name="vitrine ui", team="vitrine").status_code == 303
    page = get(app_client, "/role/vitrine%20dev")
    choices = page[page.index('id="member"'):page.index("</select>", page.index('id="member"'))]
    # Ni lui, ni qui est au-dessus de lui, ni qui est déjà sous lui.
    assert 'value="vitrine ui"' in choices
    assert not any(f'value="{one}"' in choices for one in ("vitrine dev", "vitrine cto", "vitrine seo"))
    placed = post(app_client, "/role/vitrine%20dev/equipe", member="vitrine ui")
    assert placed.status_code == 303 and placed.headers["location"] == "/role/vitrine%20dev?ok=equipe"
    assert state(vps, "vitrine ui") == ("active", "vitrine", "vitrine dev")
    assert "dirige 2 agents" in get(app_client, "/role/vitrine%20dev")
    loop = post(app_client, "/role/vitrine%20dev/equipe", member="vitrine cto")
    assert loop.status_code == 422 and "cycle" in loop.text
    assert "Dans l'équipe de vitrine dev" in get(app_client, "/projet/vitrine/role?sous=vitrine%20dev")
    assert post(app_client, "/projet/vitrine/role", name="vitrine essai", under="vitrine dev").status_code == 303
    assert state(vps, "vitrine essai") == ("active", "vitrine", "vitrine dev")
    known = {one["role"]: one["manager"] for group in vps.call("GET", "/team").json()["groups"] for one in group["roles"]}
    assert known["vitrine ui"] == "vitrine dev" and known["vitrine cto"] is None


def test_the_person_gives_a_task_to_an_agent_of_the_group(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    seat(vps, "autre", boss="autre cto")
    given = post(app_client, "/projet/vitrine/tache", role="vitrine dev", text="Refaire <b>l'accueil</b>\nEn plus clair.")
    assert (given.status_code, given.headers["location"]) == (303, "/projet/vitrine?ok=tache")
    page = get(app_client, "/projet/vitrine")
    assert "Refaire &lt;b&gt;l&#x27;accueil&lt;/b&gt;" in page and "<b>l'accueil" not in page
    # Refusée, elle reste dans le champ ; un agent d'un autre groupe se choisit depuis le sien.
    for role, status in (("autre cto", 422), ("inconnu", 404)):
        late = post(app_client, "/projet/vitrine/tache", role=role, text="Garde-moi")
        assert late.status_code == status and ">Garde-moi</textarea>" in late.text
    assert post(app_client, "/projet/vitrine/tache", role="vitrine dev", text=" ").status_code == 422


def test_a_stopped_agent_is_shown_first_in_its_group(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    one, other = (start(vps, "vitrine dev", role="vitrine dev", subject=said, text=None)["id"] for said in ("Arrêtée", "Ensuite"))
    publish(vps, session("vitrine dev", group="vitrine", state="idle", stateAt=now() - 3_600_000))
    page = get(app_client, "/projet/vitrine")
    assert page.index("À l'arrêt") < page.index("Arrêtée") < page.index(f'action="/demande/{one}/relancer"') < page.index("À faire") < page.index("Ensuite")
    assert f"/demande/{other}/relancer" not in page
    # La carte du groupe dit la même chose.
    group = next(each for each in app_client.get("/api/team", headers=as_person()).json()["projects"] if each["name"] == "vitrine")
    assert (group["tasks"], group["stopped"]) == (2, 1)


def test_a_group_says_what_it_is_for(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert text(vps, "/projects/vitrine/brief", "# vitrine\n\nVendre en ligne\ndès janvier.\n\nLe reste.", by="vitrine cto").status_code < 300
    group = next(each for each in app_client.get("/api/team", headers=as_person()).json()["projects"] if each["name"] == "vitrine")
    assert group["about"] == "Vendre en ligne dès janvier."


def test_the_person_picks_the_colour_of_a_group(app_client, machines):
    vps = machines["serveur"]
    small_team(vps)
    assert "<h1>vitrine</h1>" in get(app_client, "/projet/vitrine")
    picked = post(app_client, "/projet/vitrine/couleur", color="violet")
    assert (picked.status_code, picked.headers["location"]) == (303, "/projet/vitrine?ok=couleur&voir=but")
    page = get(app_client, "/projet/vitrine")
    assert '<h1 style="color: var(--g-violet)">vitrine</h1>' in page and 'value="violet" aria-pressed="true"' in page and page.count('aria-pressed="true"') == 1
    assert text(vps, "/projects/vitrine/brief", "# vitrine\nUn site.", by="vitrine cto").status_code < 300
    assert 'style="color: var(--g-violet)">vitrine</a>' in get(app_client, "/edit")
    assert next(one for one in app_client.get("/api/team", headers=as_person()).json()["projects"] if one["name"] == "vitrine")["color"] == "violet"
    wrong = post(app_client, "/projet/vitrine/couleur", color='red"><b>')
    assert wrong.status_code == 422 and "<b>&" not in wrong.text and 'red">' not in wrong.text
    assert app_client.post("/projet/vitrine/couleur", data={"color": "rose"}, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    assert post(app_client, "/projet/vitrine/couleur", color="").status_code == 303
    assert "<h1>vitrine</h1>" in get(app_client, "/projet/vitrine")


def test_every_colour_has_its_two_values():
    from yah.projects import COLORS
    from yah.ui import CSS
    with open("site/src/app.css") as file:
        site = file.read()
    for one in COLORS:
        for css in (CSS, site):
            assert css.count(f"--g-{one}: #") == 2
        assert [part.split(";")[0] for part in CSS.split(f"--g-{one}: ")[1:]] == [part.split(";")[0] for part in site.split(f"--g-{one}: ")[1:]]
