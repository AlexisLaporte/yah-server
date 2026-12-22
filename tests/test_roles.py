"""Les fiches de rôle : versionnées, signées, dans le groupe du rôle et nulle part ailleurs."""
from conftest import based_on, found, seat, sid, text

ME = sid()


def test_a_card_is_versioned_with_its_author_and_synced(machines):
    portable, vps = machines["portable"], machines["serveur"]
    seat(portable, "jardin", "jardin ui", boss="jardin coo")
    path = "/actors/jardin%20ui/card"
    assert found(vps, path) is None
    written = text(portable, path, "# jardin ui\nRôle : l'interface.", by="jardin coo")
    assert written.status_code == 200 and written.headers["ETag"] == '"1"'
    read = found(vps, path)
    assert (read["role"], read["kind"], read["author"]["role"]) == ("jardin ui", "role", "jardin coo")
    assert text(vps, path, "# jardin ui\nv2", 1, by="jardin ui").status_code == 200
    assert text(portable, path, "# jardin ui\nv2 bis", 1).status_code == 412
    (synced,) = found(portable, "/texts")["texts"]
    assert (synced["role"], synced["version"], synced["author"]["machine"]) == ("jardin ui", 2, "serveur")


def test_a_card_needs_a_role_that_exists_and_a_role_that_signs(machines):
    vps = machines["serveur"]
    assert text(vps, "/actors/jardin%20ui/card", "x").status_code == 404
    seat(vps, "jardin", "jardin ui", boss="jardin coo")
    unsigned = vps.call("PUT", "/actors/jardin%20ui/card", session=ME, headers=based_on(None), json={"body": "x"})
    assert unsigned.status_code == 400 and "Yah-Role" in unsigned.json()["detail"]
    assert text(vps, "/actors/jardin%20ui/card", "x").status_code == 200


def test_the_transverse_group_has_only_cards(machines):
    portable = machines["portable"]
    seat(portable, "_", "maman")
    assert text(portable, "/actors/maman/card", "# maman", by="maman").status_code == 200
    assert found(portable, "/actors/maman/card")["group"] == "_"
    assert text(portable, "/projects/_/brief", "x").status_code == 404


def test_role_header_is_percent_encoded_utf8(machines):
    portable = machines["portable"]
    seat(portable, "atelier", "atelier données")
    written = text(portable, "/actors/atelier%20donn%C3%A9es/card", "# atelier données", by="atelier données")
    assert written.status_code == 200 and written.json()["author"]["role"] == "atelier données"
    for bad in ("atelier%FFdonn", "%C2%AB faux %C2%BB"):
        answer = portable.call("PUT", "/projects/atelier/brief", session=ME,
                               headers={"If-None-Match": "*", "Yah-Role": bad}, json={"body": "x"})
        assert answer.status_code == 400, bad
