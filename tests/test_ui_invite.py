"""Les écrans d'une invitation : rien ne passe pour du HTML, un refus n'apprend rien, et une personne sans espace n'est menée qu'à ce qui lui est ouvert."""
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from test_host import host, online, service  # noqa: F401
from yah import ui_groups, ui_invite
from yah.members import Member
from yah.ui_login import account_page

ME = SimpleNamespace(name="Lou <b>")
AT = datetime(2030, 5, 2, 9, 30, tzinfo=timezone.utc)


def test_the_people_of_a_group_are_told_apart():
    page = ui_invite.section("mare", [{"id": 7, "address": "<i>lou@exemple.fr", "state": "invitee", "at": AT, "until": AT},
                                      {"id": 2, "name": "Sam <b>", "state": "entree", "at": AT, "until": None, "device": "iPhone <i>"}])
    assert "<i>" not in page and "Sam &lt;b&gt;" in page and "iPhone &lt;i&gt;" in page
    assert "invitée, jusqu'au 02/05/2030" in page and 'action="/groupes/invitations/annuler"' in page
    assert "entrée le 02/05/2030" in page and page.count('value="retirer"') == 1 and 'name="account" value="2"' in page


def test_the_link_is_shown_once_with_what_it_is_worth():
    page = ui_invite.made(ME, "mare", "lou@exemple.fr", "https://yah.test/invitation#a<b", AT)
    assert "https://yah.test/invitation#a&lt;b</p>" in page and "jusqu'au 02/05/2030" in page and "qu'une fois" in page


def test_a_refused_invitation_keeps_the_address():
    page = ui_invite.refused(ME, "mare", 'lou"@exemple', '<p class="note bad">Non</p>')
    assert 'value="lou&quot;@exemple"' in page and "Non" in page


def test_a_refused_link_says_the_same_everywhere():
    assert ui_invite.REFUSED in ui_invite.landing() and ui_invite.REFUSED in ui_invite.refused_link()


def test_a_name_refused_is_kept():
    assert 'value="Sam &lt;b&gt;"' in ui_invite.naming("Camille", "mare", name="Sam <b>")


@pytest.mark.parametrize("page", [
    ui_groups.home(ME, [], [], [], [], [], "", has_space=False),
    ui_groups.group(ME, {"id": 1, "name": "Camille"}, Member("k", "Lou", "mare", 2, 1, 0, "intervenant", None), [], [], {}, "", {}, None, has_space=False),
    account_page("Lou", [], "x", None, has_space=False)])
def test_without_a_space_nothing_leads_to_a_refusal(page):
    assert {one.split("?")[0] for one in re.findall(r'<a[^>]* href="(/[^"]*)"', page)} <= {"/groupes", "/compte"}


def test_the_script_is_served_before_any_sign_in(host):  # noqa: F811
    answer = host.get("/invitation.js")
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/javascript")
