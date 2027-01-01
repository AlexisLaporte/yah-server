"""Les nouveaux écrans : éteints, rien ne change ; allumés, les tâches et les groupes se lisent dans l'application, et les anciennes adresses y mènent."""
import pytest
from test_edit import as_person
from test_boite import show
from test_menu import menu
from test_between import linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401

NEW = ("/taches/1204", "/groupe", "/groupe/atelier")


def test_off_nothing_changes(app_client):
    assert [show(app_client, path).status_code for path in NEW] == [404] * 3
    assert "data-screens" not in show(app_client, "/a-faire").text
    assert "data-screens" not in show(app_client, "/taches").text


def test_on_the_application_answers_and_says_so(app_client, monkeypatch):
    monkeypatch.setenv("YAH_SCREENS", "1")
    for path in ("/a-faire", "/equipe", "/taches", *NEW):
        page = show(app_client, path)
        assert page.status_code == 200 and '<html lang="fr" data-screens="new">' in page.text, path
        assert "default-src" in page.headers["content-security-policy"]


@pytest.mark.parametrize("path", ["/boite/1204", "/demande/1204", "/boite/1204?ok=reponse"])
def test_on_an_old_link_leads_to_the_task(app_client, monkeypatch, path):
    monkeypatch.setenv("YAH_SCREENS", "1")
    answer = app_client.get(path, headers=as_person(), follow_redirects=False)
    assert (answer.status_code, answer.headers["location"]) == (303, "/taches/1204")


def test_on_a_group_page_leads_to_the_new_one_and_the_transverse_roles_keep_theirs(app_client, monkeypatch):
    monkeypatch.setenv("YAH_SCREENS", "1")
    answer = app_client.get("/projet/atelier%20bois", headers=as_person(), follow_redirects=False)
    assert (answer.status_code, answer.headers["location"]) == (303, "/groupe/atelier%20bois")
    assert app_client.get("/projet/_", headers=as_person(), follow_redirects=False).status_code == 200


@pytest.mark.parametrize("path", ["/taches", "/projet/atelier", "/boite/1204", *NEW])
def test_on_nobody_enters_without_being_known(app_client, monkeypatch, path):
    monkeypatch.setenv("YAH_SCREENS", "1")
    assert app_client.get(path, follow_redirects=False).status_code in (303, 401, 403)


def test_on_the_other_pages_have_the_same_four_places(linked, host, monkeypatch):  # noqa: F811
    linked("camille")
    monkeypatch.setenv("YAH_SCREENS", "1")
    places = [("/a-faire", "Pour moi"), ("/equipe", "Agents"), ("/taches", "Tâches"), ("/groupe", "Groupes")]
    assert menu(host.get("/historique").text) == (places, ["/taches"])
    assert menu(host.get("/projets").text) == (places, ["/groupe"])


SUITE = ("/equipe/atelier%20chef/fiche", "/groupe/atelier/agent", "/a-faire/1204")


def test_the_second_batch_stays_off_until_asked(app_client, monkeypatch):
    monkeypatch.setenv("YAH_SCREENS", "1")
    assert [show(app_client, path).status_code for path in SUITE] == [404] * 3
    assert 'data-screens="new"' in show(app_client, "/taches").text


def test_on_the_card_and_the_new_agent_are_in_the_application(app_client, monkeypatch):
    monkeypatch.setenv("YAH_SCREENS", "1")
    monkeypatch.setenv("YAH_SCREENS_SUITE", "1")
    assert all('data-screens="new suite"' in show(app_client, path).text for path in SUITE)
    for old, new in (("/role/atelier%20chef", "/equipe/atelier%20chef/fiche"), ("/projet/atelier/role?sous=atelier%20chef", "/groupe/atelier/agent?sous=atelier%20chef")):
        answer = app_client.get(old, headers=as_person(), follow_redirects=False)
        assert (answer.status_code, answer.headers["location"]) == (303, new)

    for path in ("/reglages", "/archives"):
        assert 'data-screens="new suite"' in show(app_client, path).text, path


def test_the_last_pages_stay_off_until_asked(app_client, monkeypatch):
    monkeypatch.setenv("YAH_SCREENS", "1")
    monkeypatch.setenv("YAH_SCREENS_SUITE", "1")
    assert show(app_client, "/recherche").status_code == 404
    for path in ("/historique", "/edit"):
        assert app_client.get(path, headers=as_person(), follow_redirects=False).status_code == 200, path


def test_on_activity_and_search_are_in_the_application(app_client, monkeypatch):
    for name in ("YAH_SCREENS", "YAH_SCREENS_SUITE", "YAH_SCREENS_END"):
        monkeypatch.setenv(name, "1")
    assert 'data-screens="new suite end"' in show(app_client, "/recherche").text
    for old, new in (("/historique?voir=toi&etat=faite&projet=atelier", "/taches?voir=finies&groupe=atelier&famille=person&etat=faite"), ("/historique", "/taches?voir=finies"), ("/historique?etat=autre&voir=rien", "/taches?voir=finies"),
                     ("/edit?q=bois", "/recherche?q=bois"), ("/edit", "/recherche")):
        answer = app_client.get(old, headers=as_person(), follow_redirects=False)
        assert (answer.status_code, answer.headers["location"]) == (303, new), old


def test_on_the_card_models_are_in_the_application(app_client, monkeypatch):
    assert "data-screens" not in show(app_client, "/modeles").text
    for name in ("YAH_SCREENS", "YAH_SCREENS_SUITE", "YAH_SCREENS_END"):
        monkeypatch.setenv(name, "1")
    assert 'data-screens="new suite end"' in show(app_client, "/modeles").text


def test_the_side_menu_stays_off_until_asked(app_client, monkeypatch):
    for name in ("YAH_SCREENS", "YAH_SCREENS_SUITE", "YAH_SCREENS_END"):
        monkeypatch.setenv(name, "1")
    assert 'data-screens="new suite end"' in show(app_client, "/recherche").text
    monkeypatch.setenv("YAH_SCREENS_SIDE", "1")
    assert 'data-screens="new suite end side"' in show(app_client, "/recherche").text


def test_the_graph_stays_off_until_asked(app_client, monkeypatch):
    for name in ("YAH_SCREENS", "YAH_SCREENS_SUITE", "YAH_SCREENS_END", "YAH_SCREENS_SIDE"):
        monkeypatch.setenv(name, "1")
    assert 'data-screens="new suite end side"' in show(app_client, "/recherche").text
    monkeypatch.setenv("YAH_SCREENS_GRAPH", "1")
    assert 'data-screens="new suite end side graph"' in show(app_client, "/recherche").text
