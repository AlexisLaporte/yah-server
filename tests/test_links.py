"""Qui peut demander quoi à qui : rien sans lien, un rôle seulement s'il est ouvert, et toujours la personne au milieu."""
import pytest
from fastapi import HTTPException
from yah.commons import links
from yah.commons.links import Asking
from yah.rules import Refused


@pytest.fixture
def conn(commons_db):
    return commons_db


@pytest.fixture
def people(conn):
    return [conn.execute("INSERT INTO accounts (name) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
            for name in ("Camille", "Lou", "Noé")]


@pytest.fixture
def linked(conn, people):
    camille, lou, _ = people
    link = links.ask_link(conn, camille, lou)
    links.accept(conn, lou, link)
    return link


def refused(status, gesture, *given):
    with pytest.raises(HTTPException) as error:
        gesture(*given)
    assert error.value.status_code == status


def seen(conn, who):
    return [(row["title"], row["status"]) for row in links.visible(conn, who)]


def test_nothing_goes_without_an_accepted_link(conn, people):
    camille, lou, noe = people
    refused(403, links.ask, conn, camille, Asking(lou, "Relire"))
    link = links.ask_link(conn, camille, lou)
    refused(403, links.ask, conn, camille, Asking(lou, "Relire"))
    refused(403, links.accept, conn, camille, link)
    refused(404, links.accept, conn, noe, link)
    refused(409, links.ask_link, conn, lou, camille)
    links.accept(conn, lou, link)
    links.ask(conn, camille, Asking(lou, "Relire"))
    links.ask(conn, lou, Asking(camille, "Répondre"))
    assert seen(conn, lou) == [("Relire", "recue"), ("Répondre", "recue")] and seen(conn, noe) == []
    with pytest.raises(Refused):
        links.ask_link(conn, camille, camille)


def test_a_role_is_named_only_once_opened_and_only_by_the_other(conn, people, linked):
    camille, lou, noe = people
    # Ouvert ou non, existant ou non : le même refus.
    for role in ("yah ship", "aucun rôle"):
        refused(403, links.ask, conn, lou, Asking(camille, "Livrer", role=role))
    links.open_roles(conn, camille, linked, ["yah ship"])
    assert links.opened_to(conn, lou, linked) == ["yah ship"] and links.opened_to(conn, camille, linked) == []
    refused(404, links.opened_to, conn, noe, linked)
    refused(403, links.ask, conn, camille, Asking(lou, "Livrer", role="yah ship"))
    number = links.ask(conn, lou, Asking(camille, "Livrer", role="Yah Ship"))
    # Même ouvert, le rôle ne la reçoit pas : la personne la passe, et l'autre ne sait pas à qui.
    assert seen(conn, camille) == [("Livrer", "recue")]
    refused(404, links.pass_to, conn, lou, number, "yah ship")
    links.pass_to(conn, camille, number, "yah cto")
    assert [row["passed_to"] for row in links.visible(conn, camille)] == ["yah cto"]
    assert [row["passed_to"] for row in links.visible(conn, lou)] == [None]
    refused(409, links.withdraw, conn, lou, number)
    refused(404, links.close, conn, lou, number, "faite", None)
    links.close(conn, camille, number, "faite", "Livré")
    assert links.visible(conn, lou)[0]["result"] == "Livré"
    with pytest.raises(Refused):
        links.open_roles(conn, camille, linked, ["personne"])


def test_a_session_asks_outside_only_after_its_person(conn, people, linked):
    camille, lou, _ = people
    number = links.ask(conn, camille, Asking(lou, "Valider le devis", by_role="yah ship"))
    assert seen(conn, camille) == [("Valider le devis", "a_relire")] and seen(conn, lou) == []
    refused(404, links.close, conn, lou, number, "faite", None)
    refused(404, links.release, conn, lou, number)
    links.release(conn, camille, number)
    assert seen(conn, lou) == [("Valider le devis", "recue")]
    refused(409, links.release, conn, camille, number)
    # Le rôle visé s'est refermé pendant qu'elle attendait.
    links.open_roles(conn, lou, linked, ["compta"])
    late = links.ask(conn, camille, Asking(lou, "Payer", role="compta", by_role="yah ship"))
    links.open_roles(conn, lou, linked, [])
    refused(403, links.release, conn, camille, late)


def test_cutting_closes_everything_at_once(conn, people, linked):
    camille, lou, _ = people
    links.open_roles(conn, camille, linked, ["yah ship"])
    links.ask(conn, lou, Asking(camille, "Livrer", role="yah ship"))
    links.ask(conn, camille, Asking(lou, "Payer", by_role="yah ship"))
    links.cut(conn, lou, linked)
    assert {status for _, status in seen(conn, camille)} == {"retiree"} and seen(conn, lou) == [("Livrer", "retiree")]
    refused(403, links.ask, conn, lou, Asking(camille, "Encore"))
    refused(404, links.open_roles, conn, camille, linked, ["yah ship"])
    # Reliés : on repart de rien d'ouvert.
    again = links.ask_link(conn, lou, camille)
    links.accept(conn, camille, again)
    assert links.opened_to(conn, lou, again) == []


def test_a_closed_account_is_no_longer_there(conn, people, linked):
    camille, lou, _ = people
    conn.execute("UPDATE accounts SET closed_at = now() WHERE id = %s", (lou,))
    refused(403, links.ask, conn, camille, Asking(lou, "Relire"))
    assert links.people(conn, camille) == []
