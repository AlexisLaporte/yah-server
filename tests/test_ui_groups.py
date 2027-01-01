"""La page d'un groupe pour une personne invitée : ce qu'elle a tapé survit à un refus, et rien ne passe pour du HTML."""
import pytest
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401

pytestmark = pytest.mark.usefixtures("lit")


def test_a_refused_gesture_keeps_what_was_typed(lou, role):
    one = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir <i>vite</i>", message="x")))
    said(role("mare coo", "send", to="Lou", kind="demande", subject="Autre", message="x"))
    page = lou("geste", id=one, gesture="faite", text="Mon <b>mot</b>", version=9)
    assert page.status_code == 409 and page.text.count("Mon &lt;b&gt;mot&lt;/b&gt;</textarea>") == 1
    assert page.text.count('<details class="task" open>') == 1
    assert "Choisir &lt;i&gt;vite&lt;/i&gt;" in page.text and "<i>vite" not in page.text


def test_a_refused_request_keeps_what_was_typed(lou):  # noqa: F811
    page = lou("demander", title="Une affiche", text="En <b>bleu</b>", to="inconnu")
    assert page.status_code == 404 and 'value="Une affiche"' in page.text and "En &lt;b&gt;bleu&lt;/b&gt;</textarea>" in page.text
