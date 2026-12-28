"""L'équipe dans le navigateur, page d'accueil : projets, rôles, où ils tournent, ce qui attend la
personne, ce qu'on peut reprendre (docs/lexique.md)."""
from conftest import assertion
from test_sessions import now, publish, session
from test_team import card
from test_threads import start


def as_person():
    return {"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr", sub="u-1")}


def test_the_team_shows_roles_where_they_run_and_what_waits(app_client, machines):
    vps, portable = machines["serveur"], machines["portable"]
    card(vps, "yah cto")
    card(vps, "atelier coo", group="atelier")
    publish(vps, session("yah cto", renders=["portable", "?"], state="working",
                         terminal={"kind": "tmux", "session": "yah cto"}),
            session("jardin coo", group="jardin", state="waiting", waiting="question"), session("atelier dev", group="atelier"))
    publish(portable, session("atelier coo", closed=True, cwd="/data/missions/atelier", closedAt=now() - 1000))
    card(vps, "atelier dev", group="atelier")
    start(vps, "atelier dev", role="atelier dev", text=None, subject="Refondre <b>x</b>")
    start(vps, "personne", role="yah cto")
    team = app_client.get("/api/team", headers=as_person()).json()
    assert [(one["subject"], one["isAsked"]) for one in team["awaiting"]] == [("Sujet", True)]
    # Les projets par ce qui presse : harness (une demande) avant atelier (rien n'attend).
    assert [one["name"] for one in team["projects"]][:2] == ["harness", "atelier"]
    states = {role["name"]: (role["state"], role["asks"]) for one in team["projects"] for role in one["roles"]}
    assert states["yah cto"] == ("working", 1) and states["atelier coo"] == ("closed", 0)
    # Un rôle ouvert dans un projet que yah ne tient pas reste visible.
    assert [(one["name"], one["state"], one["isKnown"]) for one in team["strays"]] == [("jardin coo", "waiting", False)]
    inside = app_client.get("/projet/harness", headers=as_person()).text
    assert "affichée sur portable" in inside and "tmux attach -t &#x27;yah cto&#x27;" in inside
    closed = app_client.get("/projet/atelier", headers=as_person()).text
    assert "<b>x</b>" not in closed and "Refondre &lt;b&gt;x&lt;/b&gt;" in closed
    assert "claude --resume" in closed and "/data/missions/atelier" in closed
    assert app_client.get("/equipe").status_code == 401 and app_client.get("/api/team").status_code == 401


def test_old_addresses_lead_to_the_team(app_client):
    for path in ("/", "/etat"):
        answer = app_client.get(path, follow_redirects=False)
        assert answer.status_code == 303 and answer.headers["location"] == "/equipe"


def test_a_session_waits_only_for_a_real_question(app_client, machines):
    vps = machines["serveur"]
    for role in ("yah cto", "yah client", "chief beta"):
        card(vps, role)
    long_ago = now() - 7 * 3600_000 - 60_000
    link = "https://claude.ai/code/session_012abc"
    publish(vps, session("yah cto", state="waiting", waiting="reply", stateAt=long_ago, link=link, terminal={"kind": "tmux", "session": "yah cto"}),
            session("yah client", state="waiting", waiting="question"))
    start(vps, "yah cto", role="yah cto", subject="En cours ici", text=None)
    start(vps, "yah cto", role="yah cto", subject="Un jour", text=None, queue="later")
    page = app_client.get("/projet/harness", headers=as_person()).text
    row = {role: page[page.index(f">{role}</a>"):].split('<div class="role', 1)[0] for role in ("yah cto", "yah client", "chief beta")}
    # Un tour fini n'attend rien, et son âge est celui de la fin du tour, pas du dernier battement.
    assert "au repos" in row["yah cto"] and "il y a 7 h" in row["yah cto"] and "attend ta réponse" in row["yah client"]
    assert "En cours ici" in row["yah cto"] and "1 maintenant · 1 plus tard" in row["yah cto"]
    assert f'href="{link}"' in row["yah cto"] and 'href="/ecran/' in row["yah cto"] and "/ecran/" not in row["yah client"]
    assert "aucune session depuis deux jours" in row["chief beta"] and "jamais" not in row["chief beta"]
    # Arrêtée après une demande à la personne, elle attend.
    start(vps, "personne", role="yah cto")
    page = app_client.get("/projet/harness", headers=as_person()).text
    assert "attend ta réponse" in page[page.index(">yah cto</a>"):].split('<div class="role', 1)[0]
    for bad in ("https://claude.ai/code/session_a?x=1", "https://exemple.fr/code/session_a", "javascript:alert(1)"):
        assert vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [session("yah cto", link=bad)]}).status_code == 422


def test_every_demand_shows_its_number(app_client, machines):
    """La personne le dit à une session : « termine 718 ». Le même partout, ses trois derniers chiffres."""
    vps = machines["serveur"]
    card(vps, "yah cto")
    ours = start(vps, "yah cto", role="yah cto", text=None, subject="À finir")["id"]
    asked = start(vps, "personne", role="yah cto")["id"]

    def shown(one):
        return f'title="n° {one}">n° {str(one)[-3:]}</span>'

    for page, one in (("/projet/harness", ours), ("/role/yah%20cto", ours), (f"/demande/{ours}", ours),
                      ("/boite", asked), (f"/boite/{asked}", asked)):
        assert shown(one) in app_client.get(page, headers=as_person()).text, page
