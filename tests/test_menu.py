"""Un seul menu : les mêmes trois pages partout, et aucune page d'avant n'est devenue introuvable."""
import re

import pytest
from test_between import linked, two  # noqa: F401
from test_boite import show
from test_host import host, online, service  # noqa: F401

MENU = [("/a-faire", "Pour moi"), ("/equipe", "Groupes"), ("/historique", "Activité")]


def menu(page: str) -> tuple[list, list]:
    inside = re.search(r'<nav class="nav pages".*?</nav>', page, re.S).group(0)
    return re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)', inside), re.findall(r'<a href="([^"]+)" aria-current="page"', inside)


@pytest.mark.parametrize(("path", "current"), [
    ("/taches", ["/equipe"]), ("/historique", ["/historique"]), ("/archives", ["/equipe"]), ("/projets/nouveau", ["/equipe"]),
    ("/reglages", []), ("/edit", []), ("/compte", []), ("/personnes", []), ("/projets", ["/equipe"])])
def test_every_page_has_the_same_menu_and_leads_to_the_account(linked, host, path, current):  # noqa: F811
    linked("camille")
    page = host.get(path)
    assert page.status_code == 200, page.text
    assert menu(page.text) == (MENU, current)
    assert re.search(r'<a class="me" href="/compte">', page.text)


def test_the_account_leads_to_everything_that_left_the_menu(linked, host):  # noqa: F811
    linked("camille")
    page = host.get("/compte").text
    for path in ("/personnes", "/projets", "/reglages"):
        assert f'href="{path}"' in page and host.get(path).status_code == 200, path
    assert 'action="/sortir"' in page


def test_the_application_knows_there_is_an_account(linked, host):  # noqa: F811
    linked("camille")
    assert host.get("/api/team").json()["hasAccount"] is True


def test_alone_the_name_leads_to_the_settings(app_client):
    page = show(app_client, "/taches").text
    assert '<a class="me" href="/reglages">' in page and "/compte" not in page
    assert show(app_client, "/api/team").json()["hasAccount"] is False
