"""Les places d'une personne dans un groupe (members.py) : qui observe lit la même chose que qui intervient, et n'y écrit rien."""
import re

import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401

pytestmark = pytest.mark.usefixtures("lit", "places")


@pytest.fixture
def places(monkeypatch):
    monkeypatch.setenv("YAH_PLACES", "1")


@pytest.fixture
def moved(go, online, mare):  # noqa: F811
    """Camille change la place de Lou dans mare."""
    def act(place):
        return go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="ajouter", place=place)
    return act


def texts(page: str) -> str:
    """Ce qui se lit dans le groupe, sans les formulaires, ni ce qui dépend de l'heure."""
    return re.sub(r"<form.*?</form>|<[^>]+>|\s+", " ", page.split("<main")[1], flags=re.S)


def test_who_observes_reads_the_same_and_writes_nothing(lou, role, moved, host):  # noqa: F811
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Affiche", message="en bleu")))
    said(role("mare web", "send", reply_to=one, message="je commence"))
    before = lou().text
    assert moved("observateur").headers["location"] == "/groupes?ok=entre"
    page = lou().text
    for shown in ("Affiche", "en bleu", "je commence", "Ancienne tâche"):
        assert shown in before and shown in page, shown
    assert "texte ancien" not in page and "Tu observes ce groupe" in page and "<form" not in page.split("<main")[1]
    # Tout geste est refusé par le serveur, pas seulement caché.
    assert lou("demander", title="x", text="y").status_code == 403
    for gesture in ("ecrire", "faite", "abandonnee"):
        assert lou("geste", id=one, gesture=gesture, text="x", version=1).status_code == 403, gesture
    # Ce qui s'écrit ensuite se lit, et la session qui l'écrit en est prévenue.
    assert "Lou" in said(role("mare web", "send", reply_to=one, message="affiche posée"))
    assert "affiche posée" in lou().text


def test_nothing_is_given_to_who_observes(lou, role, moved, host, linked):  # noqa: F811
    moved("observateur")
    refused = role("mare coo", "send", to="Lou", kind="demande", subject="x", message="x")
    assert refused.status_code == 422 and "observe ce groupe" in refused.text
    mine = number(said(role("mare web", "task", action="create", subject="Affiche")))
    refused = role("mare web", "task", action="update", id=mine, turn="Lou", result="Bleue ?")
    assert refused.status_code == 422 and "observe ce groupe" in refused.text


def test_changing_place_gives_back_what_was_carried_and_opens_nothing(lou, role, moved):  # noqa: F811
    carried = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir le traiteur", message="Deux devis")))
    shared = number(said(role("mare web", "task", action="create", subject="Affiche")))
    said(role("mare web", "task", action="update", id=shared, turn="Lou", result="Bleue ?"))
    moved("observateur")
    assert "observe désormais" in said(role("mare coo", "send", action="read", id=carried))
    back = said(role("mare web", "task"))
    assert "Affiche" in back.split("Maintenant")[1] and "à deux" not in back
    # Redevenir intervenant : il relit exactement la même chose, rien d'avant sa première venue.
    page = texts(lou().text)
    assert moved("intervenant").headers["location"] == "/groupes?ok=entre"
    again = lou().text
    assert "texte ancien" not in again and "Ancienne tâche" in again
    assert [one for one in ("Choisir le traiteur", "Affiche") if one in page] == [one for one in ("Choisir le traiteur", "Affiche") if one in again]
    assert "Tu observes" not in again and lou("demander", title="Encore", text="y").status_code == 303
    assert moved("intervenant").status_code == 409 and moved("chef").status_code == 422


@pytest.fixture
def private(linked, host):  # noqa: F811
    """Camille rend un rôle privé, ou le montre."""
    def act(name, wanted=True):
        linked("camille")
        return host.post(f"/api/agents/{name}/private", json={"isPrivate": wanted}, headers={"Origin": ORIGIN})
    return act


def test_a_private_role_does_not_exist_for_the_others(lou, role, private):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    own = number(said(role("mare secret", "task", action="create", subject="Négocier le loyer", description="en douce")))
    given = number(said(role("mare secret", "send", to="mare web", kind="demande", subject="Retirer la page prix", message="avant lundi")))
    said(role("mare web", "send", reply_to=given, message="laquelle au juste ?"))
    assert all(one in lou().text for one in ("mare secret", "Négocier le loyer", "avant lundi"))
    shown = private("mare%20secret")
    assert shown.status_code == 200 and shown.json()["isPrivate"] and "private" in shown.json()["can"]
    page = lou().text
    for hidden in ("mare secret", "Négocier le loyer", "en douce", "Retirer la page prix", "avant lundi", "laquelle au juste"):
        assert hidden not in page, hidden
    assert "Une demande d'un rôle privé" in page.replace("&#x27;", "'") and f"n° {given}" in page and f"n° {own}" not in page
    # Son nom ne se devine pas non plus : la réponse d'un nom inconnu.
    first, unknown = (lou("demander", title="x", text="y", to=one) for one in ("mare secret", "personne ici"))
    assert first.status_code == unknown.status_code == 404
    # Ce qu'il fait ensuite ne se lit de personne, et la session d'en face n'est pas prévenue d'un lecteur.
    assert "Lisible par" not in said(role("mare secret", "send", to="mare web", kind="demande", subject="Encore", message="discret"))
    assert "discret" not in lou().text and "Encore" not in lou().text


def test_a_private_role_gives_nothing_to_others(lou, role, private):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    shared = number(said(role("mare secret", "send", to="Lou", kind="demande", subject="Choisir", message="Deux devis")))
    refused = private("mare%20secret")
    assert refused.status_code == 409 and f"n° {shared}" in refused.text
    said(role("mare secret", "task", action="update", id=shared, status="dropped", result="Finalement non"))
    assert private("mare%20secret").status_code == 200
    refused = role("mare secret", "send", to="Lou", kind="demande", subject="Choisir", message="x")
    assert refused.status_code == 422 and "ton rôle est privé" in refused.text


def test_a_private_role_and_another_person_never_meet_in_a_task(lou, role, private):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    private("mare%20secret")
    given = number(said(role("mare secret", "send", to="mare web", kind="demande", subject="Retirer la page prix", message="en douce")))
    # Un rôle visible ne la lui passe pas : ni le tour, ni la tâche, même après un autre porteur.
    for wish in ({"turn": "Lou", "result": "Laquelle ?"}, {"assignee": "Lou"}):
        refused = role("mare web", "task", action="update", id=given, **wish)
        assert refused.status_code == 422 and "vient d'un rôle privé" in refused.text and "tes propres mots" in refused.text, wish
    passed = number(said(role("mare web", "task", action="create", subject="Affiche")))
    said(role("mare web", "task", action="update", id=passed, assignee="mare secret"))
    said(role("mare secret", "task", action="update", id=passed, assignee="mare web"))
    assert role("mare web", "task", action="update", id=passed, turn="Lou", result="Bleue ?").status_code == 422
    # Et ce qu'elle suit ne va pas chez lui.
    shared = number(said(role("mare web", "task", action="create", subject="Vitrine")))
    said(role("mare web", "task", action="update", id=shared, turn="Lou", result="Bleue ?"))
    lou("geste", id=shared, gesture="ecrire", text="Oui", version=1)
    refused = role("mare web", "task", action="update", id=shared, assignee="mare secret")
    assert refused.status_code == 422 and "« Lou » suit cette tâche" in refused.text
    assert "Vitrine" in lou().text and "en douce" not in lou().text and "Retirer la page prix" not in lou().text


def test_what_a_private_chief_writes_is_silent(lou, role, private):  # noqa: F811
    role("mare tete", group="mare")
    role("mare nord", group="mare", manager="mare tete")
    closed, talked = (number(said(role("mare nord", "task", action="create", subject=one))) for one in ("Finir la carte", "Finir le menu"))
    private("mare%20tete")
    assert "Lisible par" not in said(role("mare tete", "send", reply_to=talked, message="mot du chef"))
    assert "Lisible par" not in said(role("mare tete", "task", action="update", id=closed, status="completed", result="résultat du chef"))
    page = lou().text
    assert "Finir la carte" in page and "Finir le menu" in page
    for hidden in ("mot du chef", "résultat du chef", "mare tete"):
        assert hidden not in page, hidden
    # De nouveau visible, ce qu'il a écrit en privé le reste.
    private("mare%20tete", False)
    said(role("mare tete", "send", reply_to=talked, message="mot au grand jour"))
    page = lou().text
    assert "mot au grand jour" in page and "mot du chef" not in page and "résultat du chef" not in page


def test_a_role_already_known_elsewhere_is_not_hidden(role, private, linked, host):  # noqa: F811
    role("jardin coo", group="jardin")
    link = re.search(r'name="link" value="(\d+)"', linked("camille").text).group(1)
    linked("camille", "ouvrir", link=link, role="jardin coo")
    refused = private("jardin%20coo")
    assert refused.status_code == 409 and "ouvert à « Lou »" in refused.text
    linked("camille", "ouvrir", link=link)
    assert private("jardin%20coo").status_code == 200
    # Privé, il ne s'ouvre plus à personne, et n'entre dans aucun projet partagé.
    assert "jardin coo" not in linked("camille").text and linked("camille", "ouvrir", link=link, role="jardin coo").status_code == 422
    host.cookies.clear()
    refused = role("jardin coo", "project", action="create", project="Verger")
    assert refused.status_code == 422 and "Ton rôle est privé" in refused.text
    private("jardin%20coo", False)
    said(role("jardin coo", "project", action="create", project="Verger"))
    refused = private("jardin%20coo")
    assert refused.status_code == 409 and "dans le projet partagé « Verger »" in refused.text


def test_showing_it_again_opens_only_what_follows(lou, role, private, monkeypatch):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    private("mare%20secret")
    said(role("mare secret", "task", action="create", subject="Négocier le loyer", description="en douce"))
    # Éteint, la place ne se règle plus, mais ce qui est privé le reste.
    monkeypatch.delenv("YAH_PLACES")
    assert private("mare%20secret", False).status_code == 404 and "Négocier" not in lou().text
    monkeypatch.setenv("YAH_PLACES", "1")
    assert private("mare%20secret", False).status_code == 200
    said(role("mare secret", "task", action="create", subject="Repeindre"))
    page = lou().text
    assert "mare secret" in page and "Repeindre" in page and "Négocier" not in page and "en douce" not in page


def test_leaving_or_shutting_it_closes_everything(lou, go, online, role, moved, mare, monkeypatch):  # noqa: F811
    moved("observateur")
    assert "observateur" in go("camille").text
    # Éteint, ou servi par un yah qui ne connaît pas cette place : le groupe lui est fermé, il n'y redevient pas intervenant.
    monkeypatch.delenv("YAH_PLACES")
    assert lou().status_code == 404 and lou("demander", title="x", text="y").status_code == 404
    assert "« Lou »" not in said(role("mare coo", "send", to="mare web", kind="demande", subject="Après", message="x"))
    assert moved("observateur").status_code == 422
    monkeypatch.setenv("YAH_PLACES", "1")
    assert lou().status_code == 200
    assert go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="retirer").headers["location"] == "/groupes?ok=sorti"
    assert lou().status_code == 404
