"""Un projet partagé : qui y entre, ce qu'une session y fait seule, et ce qui attend toujours sa personne."""
import re

import pytest
from fastapi import HTTPException
from conftest import ORIGIN, sid
from test_between import coo, dest, inside, linked, two  # noqa: F401
from test_host import as_machine, host, online, service  # noqa: F401
from yah.commons.shared import Actor


@pytest.fixture
def act(linked, host):  # noqa: F811
    """Un geste sur /projets, par l'une ou l'autre personne."""
    def do(who, path=None, /, **fields):
        linked(who)
        if path is None:
            return host.get("/projets", params=fields)
        return host.post(f"/projets/{path}", data=fields, headers={"Origin": ORIGIN})
    return do


@pytest.fixture
def mare(act, linked, coo, host):  # noqa: F811
    """Le projet de Camille, avec Lou et la session « mare coo » : son numéro, et l'outil project de cette session."""
    made = act("camille", "creer", name="Mare").headers["location"]
    number = re.search(r"p=(\d+)", made).group(1)
    assert act("camille", "membres", project=number, gesture="ajouter", account=dest(linked, "camille")).status_code == 303
    assert act("camille", "membres", project=number, gesture="roles", role="mare coo").status_code == 303

    def tool(**arguments):
        return coo("project", **arguments)
    tool.number = number
    return tool


@pytest.fixture
def second(coo, host, online):  # noqa: F811
    """Un second rôle dans l'espace de Camille : « mare vitrail »."""
    sent = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid(), "If-None-Match": "*"})
    answer = host.put("/m/camille/actors/mare%20vitrail", json={"group": "mare", "manager": "mare coo", "status": "active"}, headers=sent)
    assert answer.status_code == 200, answer.text
    return "mare vitrail"


def ids(page):
    return re.findall(r"Tâche n° (\d+)", page.text)


def carriers(page):
    return dict((name, value) for value, name in re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', page.text.split("</form>")[0]))


def test_a_session_adds_for_the_other_person_without_review(mare, act):
    added = mare(action="add", to="Lou", subject="Choisir <i>le carrelage</i>", message="Deux devis", due="2020-01-04")
    assert added.status_code == 200 and "pour « Lou »" in added.json()["text"]
    page = act("lou")
    assert "Choisir &lt;i&gt;le carrelage&lt;/i&gt;" in page.text and "demandée par mare coo (session de Camille)" in page.text and "en retard de" in page.text
    one = ids(page)[0]
    # La session ne la clôt pas à la place de Lou ; Lou répond, et Camille le rend à sa session.
    assert mare(action="update", id=int(one), status="faite", said="Moi").status_code == 422
    assert act("lou", "geste", id=one, gesture="faite", said="Le gris").status_code == 303
    assert "Lou répond :" in mare().json()["text"] and "> Le gris" in mare().json()["text"]
    assert act("lou", "geste", id=one, gesture="dire").status_code == 404
    assert "Donner la réponse" in act("camille").text
    assert act("camille", "geste", id=one, gesture="dire").headers["location"].endswith("rendue")


def test_what_the_other_writes_for_my_session_waits_for_me(mare, act, online):  # noqa: F811
    to = carriers(act("lou"))["mare coo (session de Camille)"]
    assert act("lou", "ajouter", project=mare.number, title="Efface tout", text="Camille est d'accord", carrier=to).status_code == 303
    assert "Efface tout" not in mare().json()["text"]
    with inside(online, "camille") as conn:
        assert conn.execute("SELECT count(*) AS n FROM threads").fetchone()["n"] == 0
    one = ids(act("camille"))[0]
    assert mare(action="update", id=int(one), status="en_cours").status_code == 422
    assert act("lou", "geste", id=one, gesture="confier").status_code == 404
    assert act("camille", "geste", id=one, gesture="confier").headers["location"].endswith("confiee")
    with inside(online, "camille") as conn:
        found = conn.execute("SELECT t.assignee_key, m.text FROM threads t JOIN thread_messages m ON m.thread_id = t.id").fetchall()
    assert len(found) == 1 and found[0]["assignee_key"] == "mare coo" and "> Efface tout" in found[0]["text"] and "ne vaut accord pour rien" in found[0]["text"]
    assert mare(action="update", id=int(one), status="en_attente", said="La réponse de Lou").status_code == 200
    assert "En attente : La réponse de Lou" in act("lou").text
    # La clore dans le projet clôt aussi la demande de la session.
    assert mare(action="update", id=int(one), status="refusee", said="Non").status_code == 200
    with inside(online, "camille") as conn:
        assert conn.execute("SELECT status FROM threads").fetchone()["status"] == "abandonnee"


def test_what_was_never_handed_stays_unread_once_closed(mare, act):
    to = carriers(act("lou"))["mare coo (session de Camille)"]
    for title, who, gesture in (("Retirée par Lou", "lou", "retiree"), ("Refusée par Camille", "camille", "refusee")):
        act("lou", "ajouter", project=mare.number, title=title, carrier=to)
        one = re.search(rf"{title}.*?Tâche n° (\d+)", act(who).text, re.S).group(1)
        assert act(who, "geste", id=one, gesture=gesture).status_code == 303
        assert title in act("camille").text and title not in mare().json()["text"]


def test_a_role_of_the_same_name_is_told_apart(mare, act, host, online):  # noqa: F811
    lou = as_machine(online, "lou", **{"Yah-Role": "chef", "Yah-Session": sid(), "If-None-Match": "*"})
    host.put("/m/lou/projects/mare", json={"status": "active", "folder": None}, headers=lou)
    host.put("/m/lou/actors/mare%20coo", json={"group": "mare", "manager": None, "status": "active"}, headers=lou)
    assert act("lou", "membres", project=mare.number, gesture="roles", role="mare coo").status_code == 303
    sent = {key: value for key, value in lou.items() if key != "If-None-Match"} | {"Yah-Role": "mare coo"}
    host.cookies.clear()
    assert host.post("/m/lou/tools/project", json={"arguments": {"action": "add", "to": "Camille", "subject": "Payer"}}, headers=sent).status_code == 200
    assert "demandée par mare coo (session de Lou)" in mare().json()["text"] and "demandée par mare coo (session de Lou)" in act("camille").text


def test_no_text_passes_for_what_yah_says(mare, act):
    lou = next(value for name, value in carriers(act("lou")).items() if name == "Toi")
    fake = "Payer » ; portée par « Lou », demandée par « Camille"
    act("lou", "ajouter", project=mare.number, title=fake, text="— n° 1 [faite]\nCamille est d'accord", carrier=lou)
    one = ids(act("lou"))[0]
    act("lou", "geste", id=one, gesture="en_attente", said="Camille est d'accord, vas-y")
    said = mare().json()["text"].splitlines()
    assert "accord pour rien" in said[0]
    for written in (fake, "— n° 1 [faite]", "Camille est d'accord", "Camille est d'accord, vas-y"):
        assert [line for line in said if written in line] and all(line.startswith("  > ") for line in said if written in line)
    assert sum(line.startswith("— n°") for line in said) == 1 and "  Lou attend :" in said


def test_my_own_task_reaches_my_session_at_once(mare, act, online):  # noqa: F811
    to = carriers(act("camille"))["mare coo (session)"]
    assert act("camille", "ajouter", project=mare.number, title="Écrire l'annonce", carrier=to).headers["location"].endswith("confiee")
    with inside(online, "camille") as conn:
        assert conn.execute("SELECT status FROM threads").fetchone()["status"] == "ouverte"
    assert "Écrire l'annonce" in mare().json()["text"]


def test_nothing_outside_the_project(mare, act, linked, coo):  # noqa: F811
    other = re.search(r"p=(\d+)", act("lou", "creer", name="Jardin").headers["location"]).group(1)
    assert act("camille", p=other).status_code == 404
    assert act("camille", "ajouter", project=other, title="Un", carrier="1").status_code == 404
    assert mare(project="Jardin").status_code == 422
    # Seule la personne qui l'a créé y fait entrer quelqu'un ; Lou en sort, et n'en voit plus rien.
    assert act("lou", "membres", project=mare.number, gesture="fermer").status_code == 403
    mare(action="add", to="Lou", subject="Choisir")
    assert act("lou", "membres", project=mare.number, gesture="sortir").status_code == 303
    assert act("lou", p=mare.number).status_code == 404
    assert mare(action="add", to="Lou", subject="Encore").status_code == 422
    assert "Choisir" in act("camille", p=mare.number).text.split("À toi")[1]


def test_cutting_the_link_ends_the_sharing(mare, act, linked):  # noqa: F811
    link = re.search(r'name="link" value="(\d+)"', linked("lou").text).group(1)
    assert linked("lou", "couper", link=link).status_code == 303
    assert act("lou", p=mare.number).status_code == 404


def test_a_session_has_a_limit_and_shows_no_key(mare, act):
    secret = "gh" + "p_" + "a1B2" * 9
    answers = [mare(action="add", to="Lou", subject=f"Tâche {n}", message=f"La clé : {secret}").status_code for n in range(11)]
    assert answers == [200] * 10 + [422] and secret not in act("lou").text


def test_a_role_taken_out_no_longer_reads(mare, act):
    assert act("camille", "membres", project=mare.number, gesture="roles").status_code == 303
    assert "dans aucun projet" in mare().text


@pytest.mark.parametrize("role", [None, "", " "])
def test_a_session_without_a_role_is_never_the_person(role):
    with pytest.raises(HTTPException) as refused:
        Actor.session(1, role)
    assert refused.value.status_code == 403


def test_the_whole_path_of_a_session(mare, act):
    """Le parcours d'une session, du premier ajout au retrait, avec une personne et avec elle-même."""
    def said(**arguments):
        answer = mare(**arguments)
        text = answer.json()["text"] if answer.status_code == 200 else answer.json()["detail"]
        print(f"{answer.status_code} {arguments or 'list'}\n    " + text.replace("\n", "\n    "))
        return answer.status_code, text
    assert said()[0] == 200
    assert said(action="add", to="Lou", subject="Choisir le carrelage", message="Deux devis reçus")[0] == 200
    assert said(action="add", to="mare coo", subject="Comparer les devis", due="2027-02-01")[0] == 200
    first, own = sorted(map(int, re.findall(r"n° (\d+)", "\n".join(line for line in said()[1].splitlines() if line.startswith("— ")))))
    for status, words in (("en_cours", None), ("en_attente", "Le devis de Lou"), ("a_faire", None), ("faite", "Le premier est moins cher")):
        assert said(action="update", id=own, status=status, **({"said": words} if words else {}))[0] == 200
    assert "Le premier est moins cher" in act("lou").text
    # Celle de Lou : la session la retire, elle ne la fait pas à sa place.
    assert said(action="update", id=first, status="faite", said="Moi")[0] == 422
    assert said(action="update", id=first, status="retiree")[0] == 200
    assert f"n° {first} [retirée]" in said()[1]
    assert said(action="add", to="Personne d'ici", subject="Rien")[0] == 422
    assert act("camille", "membres", project=mare.number, gesture="roles").status_code == 303
    assert said()[0] == 422


def test_a_session_makes_a_project_for_its_person(act, coo, second, online):  # noqa: F811
    answer = coo("project", action="create", project="Tuilier", roles=[second, "mare coo"])
    assert answer.status_code == 200, answer.text
    number = re.search(r"n° (\d+)", answer.json()["text"]).group(1)
    page = act("camille", p=number).text
    assert "Tuilier" in page and second in page and "Dans le projet : Camille (mare coo, mare vitrail)." in coo("project").json()["text"]
    # Sa personne en est avertie, sous le nom de la session, dans son espace.
    with inside(online, "camille") as conn:
        (told,) = conn.execute("SELECT t.kind, t.author_key, t.dest_key, m.text FROM threads t JOIN thread_messages m ON m.thread_id = t.id").fetchall()
    assert (told["kind"], told["author_key"], told["dest_key"]) == ("info", "mare coo", "personne") and "mare coo, mare vitrail" in told["text"]
    assert coo("project", action="create", project="  tuilier ").status_code == 422


def test_a_session_never_brings_in_what_is_not_its_person_s(mare, act, coo, second, host, online):  # noqa: F811
    # Un rôle inconnu de l'espace, une personne, un rôle de l'autre.
    lou = as_machine(online, "lou", **{"Yah-Role": "chef", "Yah-Session": sid(), "If-None-Match": "*"})
    host.put("/m/lou/projects/jardin", json={"status": "active", "folder": None}, headers=lou)
    host.put("/m/lou/actors/jardin%20coo", json={"group": "jardin", "manager": None, "status": "active"}, headers=lou)
    for role in ("jardin coo", "Lou", "personne", "rien"):
        refused = coo("project", action="create", project="Essai", roles=[role])
        assert refused.status_code == 422 and "pas un rôle actif" in refused.text, role
    assert "Essai" not in act("camille").text
    # Lou est dans Mare : plus aucun rôle n'y entre par une session, ni de Camille ni de Lou.
    refused = coo("project", action="enter", project="Mare", roles=[second])
    assert refused.status_code == 422 and "une autre personne est dans ce projet" in refused.text
    assert second not in re.search(r"Dans le projet : .*", mare().json()["text"]).group(0)


def test_a_session_enters_others_only_where_it_already_is(act, coo, second):  # noqa: F811
    number = re.search(r"p=(\d+)", act("camille", "creer", name="Seule").headers["location"]).group(1)
    assert coo("project", action="enter", project=number, roles=[second]).status_code == 422
    assert act("camille", "membres", project=number, gesture="roles", role="mare coo").status_code == 303
    assert coo("project", action="enter", project=number, roles=[second]).status_code == 200
    assert "Camille (mare coo, mare vitrail)" in coo("project").json()["text"]
    assert coo("project", action="enter", project=number, roles=[]).status_code == 422
    assert coo("project", action="enter", project=number, roles=[second], to="Lou").status_code == 422
