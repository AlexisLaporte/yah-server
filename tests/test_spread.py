"""Une demande à toute une équipe (yah/spread.py) : une étape par rôle, et un plafond de celles qui avancent à la fois."""
import pytest

from conftest import actor
from test_steps import done, head
from test_threads import on, views
from test_tools import ask, crew as base, refused, said  # noqa: F401 (base : une fixture)

CHIEF, MEMBERS = "jardin chef", ["figuier", "olivier", "poirier", "prunier", "tilleul"]


@pytest.fixture
def garden(base):  # noqa: F811
    laptop = base["portable"]
    for name, manager in ((CHIEF, None), *((one, CHIEF) for one in MEMBERS)):
        answer = actor(laptop, name, group="harness", manager=manager)
        assert answer.status_code == 200, answer.text
    return laptop


def spread(laptop, by=CHIEF, **given):
    return ask(laptop, "send", by, **{"to_team": "jardin", "subject": "Tailler", "message": "corps", "at_once": 2, **given})


def opened(laptop, **given) -> tuple[int, dict[str, int]]:
    answer = spread(laptop, **given)
    assert answer.status_code == 200, answer.text
    one = next(number for number in views(laptop, CHIEF)["later"])
    return one, {each["assignee"]: each["id"] for each in head(laptop, one, CHIEF)["steps"]}


def running(laptop) -> list[str]:
    return [name for name in MEMBERS if views(laptop, name)["now"]]


def test_each_role_has_its_step_and_only_some_start(garden):
    one, steps = opened(garden)
    assert list(steps) == MEMBERS and running(garden) == MEMBERS[:2]
    assert head(garden, one, CHIEF)["waitingFor"] == "toutes ses étapes"
    assert head(garden, steps["figuier"], "figuier")["messages"][0]["text"] == "corps"


def test_the_next_starts_when_one_ends_done_or_dropped(garden):
    _, steps = opened(garden)
    # Le second finit deux fois de suite : la file avance, sans attendre le premier.
    done(garden, steps["olivier"], "olivier")
    assert running(garden) == ["figuier", "poirier"]
    done(garden, steps["poirier"], "poirier", "abandonnee")
    assert running(garden) == ["figuier", "prunier"]
    done(garden, steps["figuier"], "figuier")
    assert running(garden) == ["prunier", "tilleul"]


def test_the_chief_hears_once_when_all_is_closed(garden):
    one, steps = opened(garden)
    for name in MEMBERS:
        assert views(garden, CHIEF)["news"] == []
        done(garden, steps[name], name)
    found = head(garden, one, CHIEF)
    assert views(garden, CHIEF)["now"] == [one] and found["messages"][-1]["text"] == "Toutes ses étapes sont closes : à toi de conclure."
    assert [each["result"] for each in found["steps"]] == [f"résultat de {steps[name]}" for name in MEMBERS]


def test_one_started_early_keeps_the_limit(garden):
    _, steps = opened(garden)
    assert on(garden, steps["tilleul"], "", "tilleul", "PATCH", startsAfter=None).status_code == 200
    done(garden, steps["figuier"], "figuier")
    assert running(garden) == ["olivier", "tilleul"]
    done(garden, steps["olivier"], "olivier")
    assert running(garden) == ["poirier", "tilleul"]


def test_one_put_off_leaves_its_place(garden):
    _, steps = opened(garden)
    assert on(garden, steps["figuier"], "", "figuier", "PATCH", queue="later").status_code == 200
    done(garden, steps["olivier"], "olivier")
    assert running(garden) == ["poirier", "prunier"]


def test_only_its_chief_and_once(garden):
    assert "lui seul" in spread(garden, by="figuier").json()["detail"]
    assert "équipe inconnue" in refused(garden, "send", CHIEF, to_team="mare", subject="x", message="x")
    assert "at_once" in refused(garden, "send", CHIEF, to_team="jardin", subject="x", message="x", at_once=0)
    opened(garden, about="taille")
    assert spread(garden, about="taille").status_code == 422
    assert running(garden) == MEMBERS[:2]


def test_the_tool_says_who_starts_and_who_waits(garden):
    text = said(garden, "send", CHIEF, to_team="jardin", subject="Tailler", message="corps", at_once=3)
    assert "5 étapes" in text and "« poirier ». Ensuite, un à un : « prunier », « tilleul »" in text


def test_not_in_a_craft_team(garden):
    for given in ({"equipe": "greffe", "lead": "figuier", "craft": True},):
        answer = ask(garden, "role", CHIEF, confirmed=True, **given)
        assert answer.status_code == 200, answer.text
    assert "équipe de métier" in spread(garden, by="figuier", to_team="greffe").json()["detail"]
