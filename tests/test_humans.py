"""Un humain dans un groupe d'une autre personne : ce qu'il voit, ce qu'il fait, et tout ce qui lui reste fermé."""
import re

import psycopg
import pytest
from conftest import ORIGIN, sid
from test_between import code_of, coo, linked, two  # noqa: F401
from test_host import as_machine, host, online, service  # noqa: F401
from psycopg.rows import dict_row
from yah import groups_page, humans

pytestmark = pytest.mark.usefixtures("lit")


@pytest.fixture
def lit(monkeypatch):
    monkeypatch.setenv("YAH_HUMANS", "1")


@pytest.fixture
def go(linked, host):  # noqa: F811
    """Une page ou un geste de /groupes, au nom de l'une ou de l'autre."""
    def act(name, path="", **fields):
        linked(name)
        if path and "?" not in path:
            return host.post(f"/groupes/{path}", data=fields, headers={"Origin": ORIGIN})
        return host.get(f"/groupes{path}")
    return act


@pytest.fixture
def role(online, host):  # noqa: F811
    """Une session de Camille, sous le rôle voulu : un outil, ou un rôle neuf."""
    def act(name, tool=None, group=None, manager=None, **arguments):
        mine = as_machine(online, "camille", **{"Yah-Role": name if tool else "chef", "Yah-Session": sid()})
        host.cookies.clear()
        if tool:
            return host.post(f"/m/camille/tools/{tool}", json={"arguments": arguments}, headers=mine)
        first = {**mine, "If-None-Match": "*"}
        host.put(f"/m/camille/projects/{group}", json={"status": "active", "folder": None}, headers=first)
        assert host.put(f"/m/camille/actors/{name}", json={"group": group, "manager": manager, "status": "active"}, headers=first).status_code == 200
    return act


@pytest.fixture
def mare(go, coo, role, online):  # noqa: F811
    """Le groupe mare de Camille, avec une tâche d'avant, puis Lou qui y entre."""
    role("mare web", group="mare", manager="mare coo")
    role("jardin coo", group="jardin")
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Ancienne tâche", message="texte ancien"))
    entered = go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="ajouter")
    assert entered.headers.get("location") == "/groupes?ok=entre", entered.text
    return f"?c={online.accounts['Camille']}&g=mare"


def said(answer) -> str:
    assert answer.status_code == 200, answer.text
    return answer.json()["text"]


def number(text: str) -> int:
    return int(re.search(r"n° (\d+)", text).group(1))


@pytest.fixture
def lou(go, mare):
    """Lou dans mare : la page, ou un geste."""
    where = dict(one.split("=") for one in mare[1:].split("&"))

    def act(path="", **fields):
        return go("lou", path, **where, **fields) if path else go("lou", f"/chez{mare}")
    return act


def test_everything_is_shut_until_it_is_lit(go, online, monkeypatch):  # noqa: F811
    monkeypatch.delenv("YAH_HUMANS")
    account = online.accounts["Lou"]
    assert go("camille").status_code == 404 and go("camille", f"?c={account}&g=mare").status_code == 404
    for path in groups_page.PATHS - {"/groupes", "/groupes/chez", "/groupes/tache"}:
        assert go("camille", path.removeprefix("/groupes/"), account=account, group="mare", gesture="ajouter", c=account, g="mare").status_code == 404


def test_what_was_written_before_stays_shut(lou, role):
    page = lou().text
    assert "Ancienne tâche" in page and "<b>mare web</b> <em>agent</em>" in page and "texte ancien" not in page and "Écrite avant ton arrivée" in page
    fresh = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Neuve", message="texte neuf")))
    said(role("mare web", "send", reply_to=fresh, message="un échange entre agents"))
    said(role("mare web", "task", action="create", subject="Sans texte"))
    page = lou().text
    assert page.count("Écrite avant ton arrivée") == 1 and page.count("Rien d'autre que son titre") == 1
    assert "texte neuf" in page and "un échange entre agents" in page
    said(role("mare web", "task", action="update", id=fresh, status="completed", result="résultat neuf"))
    assert "résultat neuf" in lou().text


def test_other_groups_and_what_the_person_types_are_never_shown(lou, role, host, online):  # noqa: F811
    said(role("jardin coo", "task", action="create", subject="Tailler la haie"))
    said(role("jardin coo", "send", to="mare web", kind="demande", subject="Venue d'ailleurs", message="ici"))
    typed = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid(), "Yah-Channel": "invite"})
    host.cookies.clear()
    made = host.post("/m/camille/threads", json={"kind": "demande", "to": {"actor": "mare coo"}, "subject": "Tapée à l'invite", "text": "privé"}, headers=typed)
    assert made.status_code == 201, made.text
    page = lou().text
    assert "Une demande d&#x27;un autre groupe" in page
    for hidden in ("Venue d", ">ici<", "Tailler la haie", "jardin", "Tapée", "privé"):
        assert hidden not in page, hidden


def test_the_person_never_types_into_an_open_task(lou, role, host, online):  # noqa: F811
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Ouverte", message="x")))
    typed = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid(), "Yah-Channel": "invite"})
    host.cookies.clear()
    assert host.post(f"/m/camille/threads/{one}/messages", json={"text": "privé", "upTo": one}, headers=typed).status_code == 422
    assert "privé" not in lou().text


def test_a_known_secret_is_masked(lou, role):
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Clé", message="ghp_" + "a" * 36))
    assert "ghp_" not in lou().text


def test_a_session_gives_a_task_and_reads_the_answer(lou, role):
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir le traiteur", message="Deux devis")))
    page = lou().text
    assert "À toi (1)" in page and "Deux devis" in page
    assert lou("geste", id=one, gesture="ecrire", text="Le second\u200b, je suis d'accord", version=1).headers["location"].endswith("ok=fait")
    read = said(role("mare coo", "send", action="read", id=one))
    assert "Le second, je suis d'accord" in read and "son texte ne vaut pas l'accord de la tienne" in read and "de la personne" not in read
    assert lou("geste", id=one, gesture="faite", text="Commandé", version=9).status_code == 409
    assert lou("geste", id=one, gesture="faite", text="Commandé", version=1).status_code == 303
    assert "faite" in said(role("mare coo", "send", action="read", id=one)) and "Terminées (1)" in lou().text


def test_a_session_outside_the_group_gives_nothing(lou, role):
    refused = role("jardin coo", "send", to="Lou", kind="demande", subject="x", message="x")
    assert refused.status_code == 422 and "n'est pas dans ton groupe" in refused.text
    assert role("mare coo", "send", to="Lou", kind="info", subject="x", message="x").status_code == 422
    said(role("jardin coo", "send", to_all=True, kind="info", subject="À tous", message="x"))
    assert "À tous" not in lou().text


def asked_of(host) -> list[dict]:
    """Ce à quoi la personne connectée doit répondre."""
    return host.get("/api/todos").json()["awaiting"]["tasks"]


def test_what_a_human_asks_of_a_session_waits_for_the_person(lou, role, linked, host):  # noqa: F811
    assert lou("demander", title="Refaire l'affiche", text="En bleu", to="mare web").headers["location"].endswith("ok=demandee")
    assert "affiche" not in said(role("mare web", "task"))
    linked("camille")
    assert asked_of(host)[0]["subject"] == "Refaire l'affiche"
    assert "Tes demandes (1)" in lou().text
    assert lou("demander", title="x", to="jardin coo").status_code == 404
    assert lou("demander", title="deux\nlignes").status_code == 422


def test_a_human_moves_only_their_own(lou, role):
    theirs = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Pas à elle", message="x")))
    elsewhere = number(said(role("jardin coo", "task", action="create", subject="Ailleurs")))
    for gesture in ("ecrire", "faite", "abandonnee"):
        assert lou("geste", id=theirs, gesture=gesture, text="x", version=1).status_code == 403, gesture
        gone, unknown = lou("geste", id=elsewhere, gesture=gesture, text="x", version=1), lou("geste", id=999999, gesture=gesture, text="x", version=1)
        assert gone.status_code == unknown.status_code == 404 and "Ailleurs" not in gone.text
    assert lou("geste", id=theirs, gesture="ranger", text="x", version=1).status_code == 422


def test_nothing_else_of_the_space_opens(lou, go, role, linked, host, online, mare):  # noqa: F811
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="À Lou", message="x")))
    linked("lou")
    for path in (f"/boite/{one}", "/projet/mare", "/role/mare%20coo", f"/groupes/chez{mare.replace('mare', 'jardin')}", "/groupes/chez?c=999&g=mare"):
        assert host.get(path).status_code == 404, path
    assert "mare" not in host.get("/equipe").text
    # Les membres se règlent chez soi : Lou n'en ajoute ni n'en retire chez Camille.
    assert go("lou", "membres", account=online.accounts["Camille"], group="mare", gesture="ajouter").status_code == 404
    assert go("lou", "membres", account=online.accounts["Lou"], group="mare", gesture="retirer").status_code == 404
    assert lou().status_code == 200


def test_a_guest_opens_no_session(lou, role, linked, host, online):  # noqa: F811
    """Ni bouton ni état du démarrage chez elle, et le geste ne trouve pas l'agent de l'autre."""
    mine = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})
    host.cookies.clear()
    stopped = {"sid": sid(), "role": "mare web", "name": "mare web", "group": "mare", "state": "idle", "at": 1, "closedAt": 1, "startup": "trust", "cwd": "/home/camille/secret"}
    sent = host.put("/m/camille/machines/serveur/sessions", json={"sessions": [stopped], "mod": "0.106.0"}, headers=mine)
    assert sent.status_code == 200, sent.text
    page = lou().text
    assert "Ouvrir" not in page and "faire confiance" not in page and "/home/camille" not in page
    assert host.post("/api/roles/mare web/open", headers={"Origin": ORIGIN}).status_code == 404
    linked("camille")
    assert host.post("/api/roles/mare web/open", headers={"Origin": ORIGIN}).status_code == 409


def test_a_form_from_elsewhere_is_refused(lou, linked, host, online):  # noqa: F811
    linked("camille")
    for path in ("membres", "demander", "geste"):
        assert host.post(f"/groupes/{path}", data={"account": online.accounts["Lou"], "group": "mare", "gesture": "retirer"}, headers={"Origin": "https://ailleurs.example"}).status_code == 403
    assert lou().status_code == 200


def test_leaving_the_group_shuts_at_once_and_gives_back(lou, go, role, online):  # noqa: F811
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="À rendre", message="x")))
    assert go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="retirer").headers["location"] == "/groupes?ok=sorti"
    assert lou().status_code == 404 and lou("geste", id=one, gesture="faite", text="x", version=1).status_code == 404 and lou("demander", title="x").status_code == 404
    assert "Lou n'est plus dans le groupe" in said(role("mare coo", "send", action="read", id=one))
    assert role("mare coo", "send", to="Lou", kind="demande", subject="x", message="x").status_code == 422


def test_a_cut_link_shuts_at_once_and_a_new_one_opens_nothing(lou, linked):  # noqa: F811
    link = re.search(r'name="link" value="(\d+)"', linked("lou").text).group(1)
    assert linked("lou", "couper", link=link).status_code == 303
    assert lou().status_code == 404
    assert linked("lou", "rejoindre", code=code_of(linked, "camille")).status_code == 303
    assert lou().status_code == 404


def test_coming_back_opens_nothing_written_before(lou, go, role, online):  # noqa: F811
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Pendant", message="écrit pendant"))
    assert "écrit pendant" in lou().text
    for gesture in ("retirer", "ajouter"):
        assert go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture=gesture).status_code == 303
    assert "Pendant" in lou().text and "écrit pendant" not in lou().text


def test_a_role_keeps_its_name(go, role, coo, online):  # noqa: F811
    role("Lou", group="mare")
    refused = go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="ajouter")
    assert refused.status_code == 409 and "déjà le nom d" in refused.text


def test_a_role_that_moves_in_brings_nothing_of_before(lou, role, linked, host, online):  # noqa: F811
    said(role("jardin coo", "task", action="create", subject="Tailler chez un client", description="secret du jardin"))
    mine = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})
    host.cookies.clear()
    asked = host.post("/m/camille/tools/role", json={"arguments": {"move": "jardin coo", "group": "mare"}}, headers=mine)
    assert asked.status_code == 409, asked.text
    assert "Lou" in asked.text and "lira" in asked.text
    raw = host.put("/m/camille/actors/jardin%20coo", json={"group": "mare", "manager": None, "status": "active"}, headers={**mine, "If-Match": '"1"'})
    assert raw.status_code == 409 and "accord de la personne" in raw.text
    agreed = host.post("/m/camille/tools/role", json={"arguments": {"move": "jardin coo", "group": "mare"}, "confirmed": True}, headers=mine)
    assert agreed.status_code == 200, agreed.text
    # Le oui vient de la machine : la personne le lit aussi sur sa page, et Lou non.
    [told] = agreed.json()["threads"]
    linked("camille")
    page = host.get(f"/boite/{told['id']}").text
    assert "jardin coo » est entré dans" in page and "Déplacé par « mare coo »" in page and "/equipe/jardin%20coo" in page
    assert "est entré dans" not in lou().text
    said(role("jardin coo", "task", action="create", subject="Écrite dans mare"))
    page = lou().text
    assert "Écrite dans mare" in page and "Tailler" not in page and "secret du jardin" not in page


def test_a_new_role_in_a_shared_group_is_told_to_the_person(lou, role, linked, host):  # noqa: F811
    made = role("mare coo", "role", write="mare neuf", text="# mare neuf\nRôle : tu tiens mare neuf.\n")
    assert made.status_code == 200, made.text
    [told] = made.json()["threads"]
    linked("camille")
    page = host.get(f"/boite/{told['id']}").text
    assert "mare neuf » est entré dans" in page and "Créé par « mare coo »" in page
    assert "est entré dans" not in lou().text
    alone = role("jardin coo", "role", write="jardin neuf", text="# jardin neuf\nRôle : tu tiens jardin neuf.\n")
    assert alone.status_code == 200 and alone.json()["threads"] == [], alone.text


def test_a_task_passed_on_brings_what_the_group_said(lou, role):
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="À passer", message="la demande")))
    said(role("mare web", "send", reply_to=one, message="entre sessions"))
    told = said(role("mare web", "task", action="update", id=one, assignee="Lou"))
    assert "Lisible par Lou" in told
    said(role("mare coo", "send", reply_to=one, message="pour toi, Lou"))
    page = lou().text
    assert "À toi (1)" in page and "la demande" in page and "pour toi, Lou" in page and "entre sessions" in page


def test_a_request_passed_to_a_session_shows_its_work_and_not_what_the_person_told_it(lou, role, linked, host):  # noqa: F811
    lou("demander", title="Une affiche", text="bleue")
    linked("camille")
    one = asked_of(host)[0]["id"]
    assert lou("geste", id=one, gesture="ecrire", text="mon mot", version=1).status_code == 303
    linked("camille")
    page = host.get(f"/boite/{one}").text
    version = re.search(r'name="version" value="(\d+)"', page).group(1)
    passed = host.post(f"/demande/{one}/passer", data={"role": "mare web", "version": version, "text": "consigne pour la session"}, headers={"Origin": ORIGIN})
    assert passed.status_code == 303, passed.text[:3000]
    said(role("mare web", "send", reply_to=one, message="note de travail"))
    page = lou().text
    assert "mon mot" in page and "Tes demandes (1)" in page and "note de travail" in page and "consigne pour" not in page
    said(role("mare web", "task", action="update", id=one, status="completed", result="affiche prête"))
    page = lou().text
    assert "affiche prête" in page and "consigne pour" not in page


def test_who_closes_a_human_request_elsewhere_is_told(lou, role, linked, host):  # noqa: F811
    lou("demander", title="Une affiche")
    linked("camille")
    one = asked_of(host)[0]["id"]
    version = re.search(r'name="version" value="(\d+)"', host.get(f"/boite/{one}").text).group(1)
    assert host.post(f"/demande/{one}/passer", data={"role": "jardin coo", "version": version}, headers={"Origin": ORIGIN}).status_code == 303
    assert "Lisible par Lou" in said(role("jardin coo", "task", action="update", id=one, status="completed", result="prête"))
    assert "prête" in lou().text


def test_a_session_is_told_who_reads(lou, role):
    assert "Lisible par Lou" in said(role("mare coo", "send", to="mare web", kind="demande", subject="x", message="x"))
    assert "Lisible par Lou" in said(role("mare web", "task", action="create", subject="y"))
    mine = number(said(role("mare web", "task", action="create", subject="z")))
    assert "Lisible par" not in said(role("mare web", "task", action="update", id=mine, priority="P2"))
    assert "Lisible par Lou" in said(role("mare web", "task", action="update", id=mine, status="completed", result="fait"))
    assert "Lisible par" not in said(role("jardin coo", "task", action="create", subject="ailleurs"))


def test_a_session_never_speaks_as_someone(lou, role, host, online):  # noqa: F811
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="À Lou", message="x")))
    for tool, given in (("task", {"action": "update", "id": one, "status": "completed", "result": "x"}), ("send", {"reply_to": one, "message": "x"}), ("task", {})):
        refused = role("Lou", tool, **given)
        assert refused.status_code in (409, 422) and "pas un rôle actif" in refused.text, refused.text
    mine = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})
    for wish in ({"group": "mare", "manager": None, "status": "archived"}, {"group": "mare", "manager": None, "status": "active"}):
        assert host.put("/m/camille/actors/Lou", json=wish, headers={**mine, "If-Match": '"1"'}).status_code == 409
    assert host.put("/m/camille/actors/mare%20web", json={"group": "mare", "manager": "mare coo", "status": "active", "name": "Lou"}, headers={**mine, "If-Match": '"1"'}).status_code == 409
    assert "À toi (1)" in lou().text


def test_what_comes_from_another_group_shows_only_its_state(lou, role):
    sent = number(said(role("jardin coo", "send", to="mare web", kind="demande", subject="Affaire Untel", message="le détail")))
    passed = number(said(role("jardin coo", "task", action="create", subject="Commencée au jardin", description="notes")))
    said(role("jardin coo", "task", action="update", id=passed, assignee="mare web"))
    said(role("mare web", "send", reply_to=sent, message="un mot"))
    # Une demande du groupe, portée un temps ailleurs.
    away = number(said(role("mare coo", "send", to="jardin coo", kind="demande", subject="Allée et venue", message="aller")))
    said(role("jardin coo", "task", action="update", id=away, assignee="mare web"))
    page = lou().text
    assert page.count("<b>Une demande d&#x27;un autre groupe</b>") == 3 and page.count("tu n'en vois que l'état") == 3
    closed = said(role("mare web", "task", action="update", id=sent, status="completed", result="rendu à Untel"))
    assert "Lisible par" not in closed
    page = lou().text
    for hidden in ("Untel", "le détail", "Commencée", "notes", "Allée", "aller<", "un mot", "jardin"):
        assert hidden not in page, hidden


def test_a_task_from_elsewhere_given_to_them_is_read(lou, role):
    one = number(said(role("jardin coo", "send", to="mare web", kind="demande", subject="Pour elle", message="à lire")))
    assert "Lisible par Lou" in said(role("mare web", "task", action="update", id=one, assignee="Lou"))
    page = lou().text
    assert "Pour elle" in page and "à lire" in page and "une session d&#x27;un autre groupe" in page


def test_what_a_role_brings_through_another_stays_shut(lou, role, host, online):  # noqa: F811
    one = number(said(role("jardin coo", "task", action="create", subject="Du temps du jardin")))
    mine = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})
    host.cookies.clear()
    assert host.post("/m/camille/tools/role", json={"arguments": {"move": "jardin coo", "group": "mare"}, "confirmed": True}, headers=mine).status_code == 200
    said(role("jardin coo", "task", action="update", id=one, assignee="mare web"))
    page = lou().text
    assert "Du temps du jardin" not in page and "Une demande d&#x27;un autre groupe" in page


def test_what_an_agent_tells_the_person_stays_shut(lou, role, linked, host, online):  # noqa: F811
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Avec la personne", message="la demande")))
    said(role("mare web", "send", reply_to=one, message="entre nous avant"))
    said(role("mare web", "task", action="update", id=one, assignee="personne"))
    said(role("mare web", "send", reply_to=one, message="dit à la personne"))
    linked("camille")
    page = host.get(f"/boite/{one}").text
    seen = re.search(r'name="upTo" value="(\d+)"', page).group(1)
    assert host.post(f"/boite/{one}/message", data={"upTo": seen, "text": "mot de la personne"}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("mare coo", "send", reply_to=one, message="encore à la personne"))
    assert "Avec la personne" not in lou().text
    host.cookies.clear()
    version = host.get(f"/m/camille/threads/{one}", headers=as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})).json()["version"]
    linked("camille")
    assert host.post(f"/demande/{one}/passer", data={"role": "mare web", "version": version, "text": "consigne privée"}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("mare web", "send", reply_to=one, message="entre nous après"))
    page = lou().text
    assert "entre nous avant" in page and "entre nous après" in page
    for hidden in ("dit à la personne", "mot de la personne", "encore à la personne", "consigne privée"):
        assert hidden not in page, hidden


def test_the_texts_of_the_group_are_read_and_the_others_are_not(lou, role):
    told = said(role("mare coo", "role", write="mare/en cours", text="# En cours\n- **Cap** : Préparer la rentrée <b>vite</b>"))
    assert "Lisible par Lou" in told
    said(role("jardin coo", "role", write="jardin/en cours", text="Semer les fèves"))
    page = lou().text
    assert "Où en est le groupe" in page and "<li><b>Cap</b> : Préparer la rentrée &lt;b&gt;vite" in page and "fèves" not in page
    assert "<b>En ce moment :</b> Cap : Préparer" in page and "<h3>En cours</h3>" not in page


def test_the_application_shows_the_way_to_the_group(lou, linked, host, mare, monkeypatch):  # noqa: F811
    linked("lou")
    found = host.get(groups_page.API).json()
    assert found["isOpen"] and [(one["group"], one["owner"]) for one in found["entered"]] == [("mare", "Camille")]
    assert "Ancienne tâche" in host.get(found["entered"][0]["href"]).text
    linked("camille")
    assert host.get(groups_page.API).json() == {"isOpen": True, "linked": ["Lou"], "entered": []}
    monkeypatch.delenv("YAH_HUMANS")
    linked("lou")
    assert host.get(groups_page.API).json() == {"isOpen": False, "linked": [], "entered": []}
    host.cookies.clear()
    assert host.get(groups_page.API).status_code == 401


def test_what_an_agent_tells_another_guest_stays_shut(lou, role, online):  # noqa: F811
    """Deux personnes invitées dans le même groupe : ce qu'on dit à l'une, l'autre ne le lit pas."""
    with psycopg.connect(next(one["database"] for one in online.spaces if one["name"] == "camille"), row_factory=dict_row) as conn:
        humans.add(conn, 990, 990, "Zoé", "mare")
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Pour Zoé", message="la demande")))
    said(role("mare web", "send", reply_to=one, message="entre nous"))
    said(role("mare web", "task", action="update", id=one, turn="Zoé", result="question à Zoé"))
    said(role("mare coo", "send", reply_to=one, message="précision pour Zoé"))
    page = lou().text
    assert "Pour Zoé" in page and "entre nous" in page and "question à Zoé" not in page and "précision pour Zoé" not in page


def test_what_an_agent_answers_to_who_asked_stays_shut(lou, role, linked, host, online):  # noqa: F811
    """La personne, ou un autre invité, demande ; un rôle du groupe porte la demande et leur répond : Lou lit la demande, pas la réponse."""
    with psycopg.connect(next(one["database"] for one in online.spaces if one["name"] == "camille"), row_factory=dict_row) as conn:
        humans.add(conn, 990, 990, "Zoé", "mare")
        zoe = next(one for one in humans.members(conn) if one.name == "Zoé")
        asked = humans.ask(conn, zoe, "Demandée par Zoé", None, None)
    linked("camille")
    passed = host.post(f"/demande/{asked['id']}/passer", data={"role": "mare web", "version": asked["version"]}, headers={"Origin": ORIGIN})
    assert passed.status_code == 303, passed.text
    wrote = host.post("/api/roles/mare%20web/messages", json={"text": "Demandée par la personne"}, headers={"Origin": ORIGIN})
    assert wrote.status_code == 201, wrote.text
    hers = wrote.json()["id"]
    for one in (asked["id"], hers):
        said(role("mare web", "send", reply_to=one, message=f"réponse {one} à qui demande"))
    page = lou().text
    assert "Demandée par Zoé" in page and "Demandée par la personne" not in page and "Une demande de Camille" in page and "à qui demande" not in page
    # Celui qui a demandé, lui, la lit.
    lou("demander", title="Demandée par Lou")
    linked("camille")
    mine = max(one["id"] for one in asked_of(host))
    version = re.search(r'name="version" value="(\d+)"', host.get(f"/boite/{mine}").text).group(1)
    assert host.post(f"/demande/{mine}/passer", data={"role": "mare web", "version": version}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("mare web", "send", reply_to=mine, message="réponse pour Lou"))
    assert "réponse pour Lou" in lou().text


def test_what_the_person_asks_from_a_page_shows_only_its_state(lou, role, linked, host):  # noqa: F811
    linked("camille")
    asked = host.post("/api/roles/mare%20web/messages", json={"text": "Prévenir Untel qu'il part\nle détail privé"}, headers={"Origin": ORIGIN})
    assert asked.status_code == 201, asked.text[:2000]
    one = asked.json()["id"]
    assert "Lisible par" not in said(role("mare web", "send", reply_to=one, message="je préviens Untel"))
    page = lou().text
    assert "Une demande de Camille" in page and "tu n'en vois que l'état et qui la porte" in page
    assert "Lisible par" not in said(role("mare web", "task", action="update", id=one, status="completed", result="Untel est prévenu"))
    assert "Untel" not in page + lou().text and "privé" not in page + lou().text


def test_what_the_person_says_when_closing_stays_shut(lou, role, linked, host):  # noqa: F811
    """À deux avec un rôle du groupe, la personne répond, puis clôt pendant le tour du rôle : ni l'un ni l'autre ne va à Lou."""
    given = number(said(role("mare web", "task", action="create", subject="À deux avec elle")))
    said(role("mare web", "task", action="update", id=given, turn="personne", result="à toi"))
    linked("camille")

    def gesture(name: str, text: str) -> None:
        seen = re.search(r'name="upTo" value="(\d+)"', host.get(f"/boite/{given}").text).group(1)
        done = host.post(f"/boite/{given}/{name}", data={"upTo": seen, "text": text}, headers={"Origin": ORIGIN})
        assert done.status_code == 303, done.status_code
    gesture("reponse", "réponse privée")
    gesture("fini", "motif privé")
    page = lou().text
    assert "À deux avec elle" in page and "Terminées (1)" in page
    assert "réponse privée" not in page and "motif privé" not in page and "à toi<" not in page


def test_a_question_to_the_person_and_its_answer_are_never_shown(lou, role, linked, host):  # noqa: F811
    one = number(said(role("mare coo", "ask", action="ask", subject="Garder Untel ?", text="Je propose que oui", options=["Oui", "Non"], about="untel")))
    assert "Untel" not in lou().text
    linked("camille")
    seen = re.search(r'name="upTo" value="(\d+)"', host.get(f"/boite/{one}").text).group(1)
    assert host.post(f"/boite/{one}/message", data={"upTo": seen, "text": "non, il part"}, headers={"Origin": ORIGIN}).status_code == 303
    page = lou().text
    assert "Untel" not in page and "il part" not in page


def test_a_team_set_apart_brings_nothing_of_its_old_group(go, coo, role, online, host):  # noqa: F811
    """L'équipe est sortie de son groupe vers un groupe neuf, puis Lou y entre ; un rôle d'une autre équipe, resté là-bas, y intervient."""
    role("mare web", group="mare", manager="mare coo")
    role("mare vitrail", group="mare")
    still = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Ouverte avant", message="ancien texte")))
    done = number(said(role("mare web", "task", action="create", subject="Close avant")))
    said(role("mare web", "task", action="update", id=done, status="completed", result="ancien résultat"))
    role("semis", group="neuf")
    mine = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid()})
    host.cookies.clear()
    for one in ("mare coo", "mare web"):
        moved = host.post("/m/camille/tools/role", json={"arguments": {"move": one, "group": "neuf"}, "confirmed": True}, headers=mine)
        assert moved.status_code == 200, moved.text
    assert go("camille", "membres", account=online.accounts["Lou"], group="neuf", gesture="ajouter").headers.get("location") == "/groupes?ok=entre"
    said(role("mare web", "send", reply_to=still, message="suite après le départ"))
    said(role("mare vitrail", "task", action="create", subject="Au vitrail seul"))
    said(role("mare coo", "send", to="mare vitrail", kind="demande", subject="Confiée au vitrail", message="affiche secrète"))
    said(role("mare vitrail", "send", to="mare coo", kind="demande", subject="Demandée par le vitrail", message="un avis"))
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Neuve", message="texte neuf"))
    page = go("lou", f"/chez?c={online.accounts['Camille']}&g=neuf").text
    assert "Neuve" in page and "texte neuf" in page and page.count("<b>Une demande d&#x27;un autre groupe</b>") == 1
    for hidden in ("Ouverte avant", "ancien", "Close avant", "suite après", "vitrail", "secrète", "un avis"):
        assert hidden not in page, hidden


def test_the_application_lists_only_the_open_tasks_given_to_them(lou, role, linked, host):  # noqa: F811
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Relire la page", message="x", priority="P1", due="2099-01-04")))
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Pas à elle", message="x"))

    def given(name):
        linked(name)
        return [task for each in host.get("/api/groupes").json()["entered"] for task in each["tasks"]]
    assert given("lou") == [{"id": one, "title": "Relire la page", "due": "2099-01-04", "isUrgent": True}] and given("camille") == []
    assert lou("geste", id=one, gesture="faite", text="Relue", version=1).status_code == 303
    assert given("lou") == []


def test_someone_linked_and_in_no_group_knows_whom_they_wait_for(linked, host):  # noqa: F811
    linked("lou")
    assert host.get("/api/groupes").json() == {"isOpen": True, "linked": ["Camille"], "entered": []}


def test_the_page_of_a_group_has_three_views_and_folds_what_is_old(lou, role):  # noqa: F811
    given = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Une longue affaire", message="le début")))
    for at in range(5):
        said(role("mare coo", "send", reply_to=given, message=f"mot {at}"))
    page = lou().text
    assert [page.count(f'<div class="view view-{name}">') for name in ("taches", "equipe", "but")] == [1, 1, 1]
    old, shown = page.index("2 messages plus anciens"), page.index("mot 2")
    assert old < page.index("mot 0") < page.index("mot 1") < page.index("</details>", old) < shown < page.index("mot 4")
    crew = page[page.index('view-equipe">'):page.index('view-but">')]
    assert "<b>mare web</b> <em>agent</em>" in crew and "<b>Camille</b>" in crew and "<b>Lou</b>" in crew


def test_a_task_for_two_says_whose_turn_it_is(lou, role):  # noqa: F811
    given = number(said(role("mare web", "task", action="create", subject="À deux avec elle")))
    said(role("mare web", "task", action="update", id=given, turn="Lou", result="à toi"))
    page = lou().text
    assert "à toi de jouer" in page and "<b>Toi</b>" in page
    version = re.search(rf'name="id" value="{given}"><input type="hidden" name="version" value="(\d+)"', page).group(1)
    assert lou("geste", id=given, gesture="ecrire", text="fait de mon côté", version=version).status_code == 303
    assert "au tour de mare web" in lou().text


def test_shut_the_address_is_a_page_in_a_browser(linked, host, monkeypatch):  # noqa: F811
    linked("lou")
    monkeypatch.setenv("YAH_HUMANS", "0")
    shut = host.get("/groupes", headers={"Accept": "text/html"})
    assert shut.status_code == 404 and "Cette page n'existe pas" in shut.text
    assert host.get("/groupes").json()["detail"] == "aucune page à cette adresse"


def give(host, linked, **fields):  # noqa: F811
    """La personne donne une tâche depuis la page de son groupe."""
    linked("camille")
    return host.post("/projet/mare/tache", data=fields, headers={"Origin": ORIGIN})


def test_the_person_gives_a_task_to_someone_of_the_group(lou, linked, host):  # noqa: F811
    assert give(host, linked, human="Lou", text="Choisir le carrelage\nDeux grès").headers["location"] == "/projet/mare?ok=donnee"
    page = host.get("/projet/mare").text
    assert "Chez une personne" in page and "Choisir le carrelage" in page and "Attendues d'un autre groupe" not in page
    seen = lou().text
    assert "À toi (1)" in seen and "Deux grès" in seen
    one = int(re.search(r'name="id" value="(\d+)"', seen).group(1))
    linked("camille")
    assert "Lou lira ce que tu écris ici." in host.get(f"/demande/{one}").text
    assert lou("geste", id=one, gesture="faite", text="Le premier", version=1).status_code == 303
    linked("camille")
    page = host.get("/projet/mare").text
    assert "Chez une personne" not in page and "Fini récemment" in page and "Le premier" in page


def test_the_person_gives_a_task_to_two(lou, linked, host, role):  # noqa: F811
    assert give(host, linked, human="Lou", role="mare web", text="Préparer l'état des lieux\nPièce par pièce").headers["location"] == "/projet/mare?ok=donnee"
    page = host.get("/projet/mare").text
    assert "mare web · avec Lou" in page and "La personne choisie (Lou) lira cette demande et tout ce qui s'y écrira ensuite, tes mots compris." in page
    seen = lou().text
    assert "au tour de mare web" in seen and "Pièce par pièce" in seen
    one = int(re.search(r'name="id" value="(\d+)"', seen).group(1))
    assert "qui la clôt" in role("mare web", "task", action="update", id=one, status="completed", result="fini").text
    said(role("mare web", "task", action="update", id=one, turn="Lou", result="La liste est prête"))
    linked("camille")
    page = host.get("/projet/mare").text
    assert "Lou · avec mare web" in page and "Chez une personne" in page


def test_the_person_shares_a_task_with_an_agent_and_nobody_reads_it(lou, linked, host, role):  # noqa: F811
    assert give(host, linked, human="personne", role="mare web", text="Signer le devis").status_code == 303
    assert "mare web · avec toi" in host.get("/projet/mare").text
    assert "Signer le devis" not in lou().text
    linked("camille")
    one = int(re.search(r'href="/demande/(\d+)">Signer le devis', host.get("/projet/mare").text).group(1))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="Il manque ta signature"))
    linked("camille")
    page = host.get("/projet/mare").text
    assert "Attendent ta réponse" in page and "Signer le devis" in page and "de mare web" in page
    alone = give(host, linked, human="personne", text="Garde-moi")
    assert alone.status_code == 422 and ">Garde-moi</textarea>" in alone.text


def test_a_task_goes_to_nobody_else(lou, linked, host, role):  # noqa: F811
    for fields, why in (({"human": "Zoé"}, "pas une personne de"), ({}, "choisis une personne"), ({"human": "mare web"}, "pas une personne de"), ({"role": "jardin coo"}, "pas dans ce groupe")):
        late = give(host, linked, text="Garde-moi", **fields)
        assert late.status_code == 422 and why in late.text and ">Garde-moi</textarea>" in late.text, late.text
    linked("camille")
    late = host.post("/projet/jardin/tache", data={"human": "Lou", "text": "x"}, headers={"Origin": ORIGIN})
    assert late.status_code == 422 and "pas une personne de" in late.text


def test_shut_a_task_only_goes_to_an_agent(lou, linked, host, monkeypatch):  # noqa: F811
    linked("camille")
    assert 'name="human"' in host.get("/projet/mare").text
    monkeypatch.setenv("YAH_HUMANS", "0")
    page = host.get("/projet/mare").text
    assert 'name="human"' not in page and "Pour qui ?" in page
    assert give(host, linked, human="Lou", text="x").status_code in (404, 422)


def test_a_guest_sees_the_colour_of_the_group_and_does_not_pick_it(lou, linked, host):  # noqa: F811
    linked("camille")
    assert host.post("/projet/mare/couleur", data={"color": "rose"}, headers={"Origin": ORIGIN}).status_code == 303
    page = lou().text
    assert '<h1 style="color: var(--g-rose)">mare</h1>' in page and "/couleur" not in page
    assert host.get(groups_page.API).json()["entered"][0]["color"] == "rose"


def test_the_step_after_the_code_is_said_to_both(go, linked, coo, online):  # noqa: F811
    """Liées, dans aucun groupe commun : l'une a le geste sous la main, l'autre lit qu'elle attend ; plus rien une fois entrée."""
    waits, acts = "doit te faire entrer dans un groupe", "ne voit encore aucun de tes groupes"
    lou = online.accounts["Lou"]
    assert acts in linked("camille").text and f'href="/groupes?avec={lou}"' in linked("camille").text
    assert waits in linked("lou").text and acts not in linked("lou").text and "Tu as bien rejoint Camille" in go("lou").text
    page = go("camille", f"?avec={lou}").text
    assert f'<option value="{lou}" selected>' in page and '<details class="box" open>' in page
    group = go("camille").text.split('name="group"')[1].split('value="')[1].split('"')[0]
    assert go("camille", "membres", account=lou, group=group, gesture="ajouter").status_code == 303
    assert acts not in linked("camille").text and waits not in linked("lou").text and "Tu as bien rejoint" not in go("lou").text
