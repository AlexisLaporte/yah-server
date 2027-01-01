"""Les équipes : un nom et un chef, qu'on change d'un geste ; un rôle peut intervenir dans une seconde."""
import psycopg
import pytest
from conftest import ORIGIN, actor, found, seat
from psycopg.rows import dict_row
from test_equipe import as_person
from test_tools import refused, said
from yah import teams


@pytest.fixture
def m(machines):
    """atelier : chef « atelier cto » ; jardin : « jardin coo », et sous lui « jardin cto » avec « jardin ui »."""
    vps = machines["serveur"]
    seat(vps, "atelier", "atelier cto", "atelier son", boss="atelier cto")
    seat(vps, "jardin", "jardin coo", "jardin cto", boss="jardin coo")
    seat(vps, "jardin", "jardin ui", boss="jardin cto")
    return vps


def role(m, name):
    return found(m, f"/actors/{name.replace(' ', '%20')}")


def boss(m, name):
    return role(m, name)["manager"]


def test_a_chief_has_a_team_with_a_name(m):
    assert [role(m, one)["leads"] for one in ("atelier cto", "jardin coo", "jardin cto", "jardin ui")] == ["atelier", "jardin", "jardin cto", None]
    assert (role(m, "jardin ui")["team"], role(m, "jardin cto")["team"], role(m, "jardin coo")["team"]) == ("jardin cto", "jardin", None)
    listed = said(m, "role", "jardin coo", equipe="*")
    assert "- Équipe « jardin cto » · chef : jardin cto · jardin ui" in listed and listed.count("Équipe") == 3


def test_another_chief_moves_the_whole_team_at_once(m):
    seat(m, "jardin", "jardin test", boss="jardin cto")
    before = found(m, "/actors")["seq"]
    answer = said(m, "role", "jardin coo", equipe="jardin cto", lead="jardin ui", new_name="technique")
    assert "Équipe « technique » · chef : jardin ui · " in answer
    assert [boss(m, one) for one in ("jardin ui", "jardin test", "jardin cto")] == ["jardin coo", "jardin ui", "jardin ui"]
    assert role(m, "jardin cto")["leads"] is None and role(m, "jardin test")["team"] == "technique"
    moved = {one["name"] for one in found(m, f"/actors?since={before}")["actors"]}
    assert {"jardin ui", "jardin test", "jardin cto"} <= moved
    # Un chef d'équipe n'en prend pas une seconde ; un nom ne sert qu'une fois.
    assert "dirige déjà" in refused(m, "role", "jardin coo", equipe="technique", lead="atelier cto")
    assert "s'appelle déjà" in refused(m, "role", "jardin coo", equipe="technique", new_name="Atelier")


def test_a_role_helps_in_a_second_team(m):
    answer = said(m, "role", "atelier cto", move="atelier son", helps="jardin cto")
    assert "dans l'équipe « atelier » (chef : « atelier cto »), intervient dans « jardin cto » (chef : « jardin cto »)" in answer
    assert role(m, "atelier son")["helps"] == {"team": "jardin cto", "lead": "jardin cto", "group": "jardin", "craft": False} and boss(m, "atelier son") == "atelier cto"
    # Les deux chefs, et celui qui est au-dessus du second, lisent ses tâches ; un collègue de l'équipe, non.
    for chief in ("atelier cto", "jardin cto", "jardin coo"):
        assert "Maintenant" in said(m, "role", chief, tasks="atelier son")
    assert "n'est pas sous" in refused(m, "role", "jardin ui", tasks="atelier son")
    assert "n'est pas sous" in refused(m, "role", "jardin cto", tasks="atelier cto")
    assert "## atelier son" in said(m, "role", "jardin cto", etat="") and "y interviennent : atelier son" in said(m, "role", "jardin cto", equipe="jardin cto")
    # Un autre changement n'y touche pas ; « » l'en retire.
    assert actor(m, "atelier son", group="atelier", manager="atelier cto").json()["helps"] is not None
    said(m, "role", "atelier cto", move="atelier son", helps="")
    assert role(m, "atelier son")["helps"] is None and "n'est pas sous" in refused(m, "role", "jardin cto", tasks="atelier son")


def test_the_chief_of_a_craft_never_reads_the_tasks_of_its_roles(m):
    seat(m, "atelier", "chef son", boss="atelier cto")
    assert "Équipe de métier « son » · chef : chef son" in said(m, "role", "atelier cto", equipe="son", lead="chef son", craft=True)
    assert "du métier « son » (chef : « chef son »)" in said(m, "role", "jardin cto", move="jardin ui", helps="son")
    assert role(m, "jardin ui")["helps"]["craft"] is True and boss(m, "jardin ui") == "jardin cto"
    said(m, "task", "jardin ui", action="create", subject="Tailler les rosiers")
    # Ni lui ni celui qui est au-dessus de lui ; sa mission, si.
    for chief in ("chef son", "atelier cto"):
        assert "n'est pas sous" in refused(m, "role", chief, tasks="jardin ui")
        assert "rosiers" not in said(m, "task", chief, action="archive", q="rosiers").replace("« rosiers »", "")
    assert "rosiers" in said(m, "role", "jardin cto", tasks="jardin ui")
    for asked in ("", "jardin ui"):
        seen = said(m, "role", "chef son", etat=asked)
        assert "## jardin ui" in seen and "Maintenant 1" in seen and "rosiers" not in seen
    assert "n'est pas sous" in refused(m, "role", "atelier cto", etat="jardin ui")
    # Le métier se dit à la création, et ne s'ôte pas ensuite.
    assert "en créant l'équipe" in refused(m, "role", "atelier cto", equipe="jardin", lead="jardin ui", craft=True)


def test_what_helping_refuses(m):
    assert "déjà son équipe" in refused(m, "role", "atelier cto", move="atelier son", helps="atelier")
    assert "sous lui" in refused(m, "role", "jardin coo", move="jardin coo", helps="jardin cto")
    assert "équipe inconnue" in refused(m, "role", "atelier cto", move="atelier son", helps="nulle part")
    said(m, "role", "atelier cto", move="atelier son", helps="jardin cto")
    assert actor(m, "jardin ui", status="archived").status_code == 200
    assert "interviennent dans l'équipe" in actor(m, "jardin cto", status="archived").json()["detail"]
    # Entré dans l'équipe où il intervenait, il en est simplement.
    assert actor(m, "atelier son", manager="jardin cto").json()["helps"] is None


def test_a_new_card_goes_to_the_head_team_of_its_group(m):
    assert "dans l'équipe « jardin » (chef : « jardin coo »)" in said(m, "role", "jardin coo", write="jardin docs", text="# jardin docs\nRôle : tu écris.")
    assert "Équipe « potager » · chef : jardin docs · encore vide" in said(m, "role", "jardin coo", equipe="potager", lead="jardin docs")


def test_the_person_changes_a_team_from_its_page(m, app_client):
    page = app_client.get("/role/jardin cto", headers=as_person()).text
    assert "Son équipe : jardin cto" in page and "Intervient aussi dans" in page
    sent = app_client.post("/role/jardin cto/chef", data={"called": "technique", "lead": "jardin ui"}, headers={**as_person(), "Origin": ORIGIN}, follow_redirects=False)
    assert sent.status_code == 303 and boss(m, "jardin cto") == "jardin ui" and role(m, "jardin ui")["leads"] == "technique"
    version = role(m, "atelier son")["version"]
    app_client.post("/role/atelier son", data={"version": version, "group": "atelier", "team": "atelier", "helps": "technique"}, headers={**as_person(), "Origin": ORIGIN})
    assert role(m, "atelier son")["helps"]["lead"] == "jardin ui"
    assert "atelier son" in app_client.get("/role/jardin ui", headers=as_person()).text


def test_teams_already_there_take_a_name_without_moving_anyone(m, database):
    before = {one["name"]: one["manager"] for one in found(m, "/actors")["actors"]}
    with psycopg.connect(database, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM teams")
        teams.fill(conn)
        teams.fill(conn)
        assert {one["name"]: one["lead"] for one in teams.every(conn)} == {"atelier": "atelier cto", "jardin": "jardin coo", "jardin cto": "jardin cto"}
    assert {one["name"]: one["manager"] for one in found(m, "/actors")["actors"]} == before


def test_a_long_name_is_only_shown(m):
    before = role(m, "jardin cto")
    assert before["longName"] is None
    assert "s'affiche « Chief Technical Officer »" in said(m, "role", "jardin coo", move="jardin cto", long_name="  Chief  Technical Officer ")
    after = role(m, "jardin cto")
    assert (after["longName"], after["name"], after["version"]) == ("Chief Technical Officer", "jardin cto", before["version"])
    assert after["seq"] > before["seq"]
    assert found(m, "/actors/Chief%20Technical%20Officer") is None
    # Le déplacer ne le lui retire pas.
    said(m, "role", "jardin coo", move="jardin cto", after="")
    assert role(m, "jardin cto")["longName"] == "Chief Technical Officer"
    shown = [one for group in found(m, "/team")["groups"] for one in group["roles"] if one["role"] == "jardin cto"]
    assert [one["longName"] for one in shown] == ["Chief Technical Officer"]
    said(m, "role", "jardin coo", move="jardin cto", long_name="")
    assert role(m, "jardin cto")["longName"] is None


def test_a_long_name_fits_on_a_line(m):
    assert "80 caractères" in refused(m, "role", "jardin coo", move="jardin cto", long_name="x" * 81)


def test_a_new_role_is_born_with_its_long_name(m):
    said(m, "role", "jardin coo", write="jardin infra", text="# jardin infra\nRôle : les serveurs.", long_name="Infrastructure")
    assert role(m, "jardin infra")["longName"] == "Infrastructure"
