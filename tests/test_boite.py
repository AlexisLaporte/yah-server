"""La boîte de la personne : ce qui l'attend, ce qu'elle y fait, la pause."""
from conftest import ORIGIN, assertion
from test_sessions import publish, session
from test_threads import call, on, start, crew, unread, views  # noqa: F401 (fixture)


def as_person(origin=ORIGIN):
    return {"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr", sub="u-1"), "Origin": origin}


def show(client, path="/boite"):
    return client.get(path, headers=as_person())


def send(client, path, **fields):
    return client.post(path, data=fields, headers=as_person(), follow_redirects=False)


def last(machine, thread):
    return call(machine, "GET", f"/threads/{thread}").json()["messages"][-1]


def test_the_person_answers_from_the_page_and_her_answer_is_signed(app_client, crew):
    laptop, vps = crew["portable"], crew["serveur"]
    asked = start(laptop, "personne", subject="Mettre <b>en ligne</b> ?", text="La 0.80 est prête.", options=["Oui", "Non"],
                  blocking=True)["id"]
    told = start(laptop, "personne", role="yah client", kind="info", subject="Livré")["id"]
    index = show(app_client).text
    assert "1 demande et 1 nouvelle" in index and "Bloqué" in index and "&lt;b&gt;en ligne" in index and "<b>en ligne" not in index
    assert index.index(f"/boite/{asked}") < index.index(f"/boite/{told}") and '<span class="count">2</span>' in index
    page = show(app_client, f"/boite/{asked}").text
    assert "La 0.80 est prête." in page and "Oui</button>" in page and "attend ta réponse" in page
    # Une précision demandée ne vaut pas réponse.
    assert send(app_client, f"/boite/{asked}/message", upTo=asked, text="Quels risques ?").status_code == 303
    assert views(vps, "yah cto")["news"] == [asked] and views(vps, "personne")["news"] == [asked, told]
    assert "Quels risques ?" in show(app_client, f"/boite/{asked}").text
    assert send(app_client, f"/boite/{asked}/reponse", upTo=asked, choice="0").headers["location"] == "/boite?ok=reponse"
    said = last(vps, asked)
    assert (said["kind"], said["author"], said["channel"], said["text"], said["choice"]) == ("faite", "personne", "page", "Oui", 0)
    # L'identité Access de la page ne regarde pas les sessions.
    assert said["session"] is said["machine"] is None
    again = send(app_client, f"/boite/{asked}/reponse", upTo=asked, text="Finalement non")
    assert again.status_code == 409 and "Finalement non" in again.text and "Refusé" in again.text
    page = show(app_client, f"/boite/{asked}").text
    assert "close : faite" in page and "Changer ta réponse" in page
    # Elle change d'avis : une nouvelle réponse, que la session lit.
    changed = send(app_client, f"/boite/{asked}/rouvrir", upTo=last(vps, asked)["id"], text="Finalement non")
    assert changed.status_code == 303 and (last(vps, asked)["kind"], last(vps, asked)["text"]) == ("faite", "Finalement non")
    assert views(vps, "yah cto")["news"] == [asked] and views(vps, "personne")["news"] == [told]


def test_her_yes_covers_only_what_the_page_showed(app_client, crew):
    laptop = crew["portable"]
    asked = start(laptop, "personne", text="Je publie ?", options=["Oui", "Non"])["id"]
    call(laptop, "POST", f"/threads/{asked}/messages", text="Et j'efface la base.")
    for gesture, fields in (("reponse", {"choice": "0"}), ("reponse", {"text": "Oui"}), ("close", {})):
        late = send(app_client, f"/boite/{asked}/{gesture}", upTo=asked, **fields)
        assert late.status_code == 409 and "a changé" in late.text and "efface la base" in late.text
    assert views(laptop, "personne")["news"] == [asked]
    # Retirée puis rouverte avec un autre texte : l'ancienne page ne vaut pas pour la nouvelle question.
    seen = last(laptop, asked)["id"]
    on(laptop, asked, "/close", status="abandonnee", result="Sans objet")
    assert "Changer ta réponse" not in show(app_client, f"/boite/{asked}").text
    call(laptop, "POST", f"/threads/{asked}/reopen", text="J'efface tout ?")
    assert send(app_client, f"/boite/{asked}/reponse", upTo=seen, choice="0").status_code == 409
    assert send(app_client, f"/boite/{asked}/reponse", upTo=last(laptop, asked)["id"], choice="1").status_code == 303


def test_a_free_answer_closes_and_a_question_is_closed_without_answer(app_client, crew):
    laptop = crew["portable"]
    free, dropped = (start(laptop, "personne")["id"] for _ in range(2))
    assert send(app_client, f"/boite/{free}/reponse", upTo=free, text=" ").status_code == 422
    send(app_client, f"/boite/{free}/reponse", upTo=free, text="Oui, demain\r\nmatin")
    assert (last(laptop, free)["kind"], last(laptop, free)["text"]) == ("faite", "Oui, demain\nmatin")
    send(app_client, f"/boite/{dropped}/close", upTo=dropped)
    assert (last(laptop, dropped)["kind"], last(laptop, dropped)["channel"]) == ("abandonnee", "page")
    assert "Rien ne t'attend" in show(app_client).text


def test_news_leave_the_box_once_read(app_client, crew):
    laptop = crew["portable"]
    first, second = (start(laptop, "personne", kind="info", subject=one)["id"] for one in ("Un", "Deux"))
    asked = start(laptop, "personne")["id"]
    assert "Marquer lu" in show(app_client, f"/boite/{first}").text
    send(app_client, f"/boite/{first}/lu", upTo=first)
    assert views(laptop, "personne")["news"] == [second, asked]
    # Tout lire s'arrête à ce que la page montrait, et ne touche pas aux demandes.
    seen = asked
    call(laptop, "POST", f"/threads/{second}/messages", text="arrivé après")
    send(app_client, "/boite/lu", upTo=seen)
    found = call(laptop, "GET", f"/threads?ids={second},{asked}").json()["threads"]
    assert [unread(one)["personne"] for one in found] == [1, 1]
    # Elle répond à une nouvelle : son auteur la lit.
    send(app_client, f"/boite/{second}/message", upTo=found[0]["last"]["id"], text="Bien reçu")
    assert views(laptop, "yah cto")["news"] == [second] and views(laptop, "personne")["news"] == [asked]


def test_what_she_typed_shows_no_answer_to_give(app_client, crew):
    vps = crew["serveur"]
    typed = start(vps, "yah cto", headers={"Yah-Channel": "invite"}, text="Regarde ça")["id"]
    assert "Rien ne t'attend" in show(app_client).text
    page = show(app_client, f"/boite/{typed}").text
    assert "Regarde ça" in page and "Envoyer la réponse" not in page and "Fermer sans répondre" not in page
    # Son porteur seul la clôt, ou elle, qui la retire.
    assert send(app_client, f"/boite/{typed}/reponse", upTo=typed, text="fait").status_code == 403
    on(vps, typed, "/close", status="faite", result="Vu")
    assert "Rouvrir la demande" in show(app_client, f"/boite/{typed}").text
    assert send(app_client, f"/boite/{typed}/rouvrir", upTo=last(vps, typed)["id"], text="Pas encore").status_code == 303
    assert views(vps, "yah cto")["news"] == [typed]
    between = start(vps, "yah client")["id"]
    page = show(app_client, f"/demande/{between}").text
    assert "corps" in page and 'portée par <a href="/role/yah%20client"><b>yah client</b></a> · demandée par' in page and "Marquer lu" not in page
    assert 'href="/role/yah%20client"' in page and 'href="/projet/harness"' in page


def test_she_writes_on_any_open_task_and_opens_its_session(app_client, crew):
    vps, link = crew["serveur"], "https://claude.ai/code/session_012abc"
    task = start(vps, "yah client", role="yah client", text=None, subject="Sa tâche")["id"]
    page = show(app_client, f"/demande/{task}").text
    assert "Sa session est fermée" in page and "Écrire à yah client sur cette tâche" in page
    publish(vps, session("yah client", link=link, terminal={"kind": "tmux", "session": "yah client"}))
    page = show(app_client, f"/demande/{task}").text
    assert f'href="{link}"' in page and "Ouvrir la session" in page and 'href="/ecran/' in page
    publish(vps, session("yah client"))
    assert "pas de lien vers Claude" in show(app_client, f"/demande/{task}").text
    done = send(app_client, f"/boite/{task}/message", upTo=task, text="Commence par le <b>mobile</b>")
    assert (done.status_code, done.headers["location"]) == (303, f"/demande/{task}?ok=message")
    said = last(vps, task)
    assert (said["author"], said["channel"], said["text"]) == ("personne", "page", "Commence par le <b>mobile</b>")
    # Le porteur le reçoit en nouvelle ; sa réponse et la clôture vont dans la boîte de la personne.
    assert views(vps, "yah client")["news"] == [task] and views(vps, "personne")["news"] == []
    call(vps, "POST", f"/threads/{task}/messages", "yah client", text="C'est noté")
    assert views(vps, "personne")["news"] == [task]
    on(vps, task, "/close", "yah client", status="faite", result="Fini")
    assert "<textarea" not in show(app_client, f"/demande/{task}").text
    assert send(app_client, f"/boite/{task}/message", upTo=task, text="Encore").status_code == 409
    # Une info entre deux rôles se lit, sans rien à y écrire.
    told = start(vps, "yah client", kind="info")["id"]
    assert "<textarea" not in show(app_client, f"/demande/{told}").text
    assert send(app_client, f"/boite/{told}/message", upTo=told, text="Et moi").status_code == 403
    # Le bandeau d'un poste, lui, ne vaut que là où elle prend déjà part.
    other = start(vps, "yah client")["id"]
    assert call(vps, "POST", f"/threads/{other}/messages", None, {"Yah-Channel": "bandeau"}, text="x").status_code == 403


def test_only_she_from_yah_acts_here(app_client, crew):
    asked = start(crew["portable"], "personne")["id"]
    path = f"/boite/{asked}/reponse"
    assert app_client.post(path, data={"text": "oui", "upTo": asked}, headers={"Origin": ORIGIN}).status_code == 401
    assert app_client.post(path, data={"text": "oui", "upTo": asked}, headers=as_person("https://ailleurs.fr")).status_code == 403
    assert send(app_client, path, text="oui").status_code == 400
    assert views(crew["portable"], "personne")["news"] == [asked]


def test_the_pause_is_hers(app_client, crew):
    laptop = crew["portable"]
    assert laptop.call("GET", "/delivery").json() == {"version": 1, "paused": None}
    assert send(app_client, "/boite/pause", action="on").status_code == 303
    assert laptop.call("GET", "/delivery").json()["paused"]["by"] == "Camille (page)"
    assert "Reprendre la remise" in show(app_client).text
    assert laptop.call("POST", "/boite/pause").status_code in (401, 403)
    send(app_client, "/boite/pause", action="off")
    assert laptop.call("GET", "/delivery").json()["paused"] is None


def test_a_question_taken_back_leaves_her_box_unless_she_wrote_in_it(app_client, crew):
    laptop = crew["portable"]
    silent = start(laptop, "personne", subject="Publier ?")["id"]
    spoken = start(laptop, "personne", subject="Effacer ?")["id"]
    assert send(app_client, f"/boite/{spoken}/message", upTo=spoken, text="Quoi donc ?").status_code == 303
    for asked in (silent, spoken):
        version = call(laptop, "GET", f"/threads/{asked}").json()["version"]
        assert on(laptop, asked, "/close", version=version, status="abandonnee", result="Sans objet.").status_code == 200
    # Celle où elle a posé une question lui dit pourquoi elle est retirée ; l'autre disparaît.
    assert views(laptop, "personne")["news"] == [spoken]
    index = show(app_client).text
    assert "Effacer ?" in index and "Publier ?" not in index
    # Rouverte, elle l'attend de nouveau.
    assert on(laptop, silent, "/reopen", text="Finalement si : je publie ?").status_code == 200
    assert views(laptop, "personne")["news"] == [silent, spoken]


def priorities(client):
    team = client.get("/api/team", headers=as_person()).json()
    return {one["subject"]: one["starredBy"] for one in team["priorities"]}


def test_she_marks_what_she_cares_for(app_client, crew):
    vps = crew["serveur"]
    first, second = (start(vps, "yah client", role="yah client", text=None, subject=one)["id"] for one in ("La première", "La seconde"))
    assert "J&#x27;y tiens" in show(app_client, f"/demande/{second}").text and priorities(app_client) == {}
    path, there = f"/demande/{second}/etoile", {"Referer": f"{ORIGIN}/projet/harness"}

    def star(on, **headers):
        return app_client.post(path, data={"on": on}, headers={**as_person(), **headers}, follow_redirects=False)
    done = star("1", **there)
    assert (done.status_code, done.headers["location"]) == (303, "/projet/harness")
    assert views(vps, "yah client")["now"] == [second, first]
    # Le porteur le voit en nouvelle ; la boîte de la personne, elle, ne se remplit pas de ses échanges.
    assert views(vps, "yah client")["news"] == [second]
    call(vps, "POST", f"/threads/{second}/messages", "yah client", text="J'avance")
    assert views(vps, "personne")["news"] == []
    assert priorities(app_client) == {"La seconde": "personne"} and "marquée d&#x27;une étoile" in show(app_client, f"/demande/{second}").text
    assert on(vps, first, role="yah client", method="PATCH", starred=True).status_code == 200
    assert priorities(app_client)["La première"] == "yah client"
    # Elle seule la retire ; ailleurs que depuis une page de yah, on revient à la demande.
    assert star("0", Referer=f"{ORIGIN}/edit").headers["location"] == f"/demande/{second}"
    assert views(vps, "yah client")["now"] == [first, second]
    assert "La seconde" not in priorities(app_client)
    assert star("2").status_code == 400 and star("1", Origin="https://ailleurs.fr").status_code == 403
    on(vps, second, "/close", "yah client", status="faite", result="Fini")
    assert star("1").status_code == 409


def test_she_writes_to_a_role_from_its_page(app_client, crew):
    vps = crew["serveur"]
    mine, other = start(vps, "yah client", role="yah client", text=None, subject="Sa tâche")["id"], start(vps, "yah cto", role="yah cto", text=None)["id"]
    page = show(app_client, "/role/yah%20client").text
    assert "Écrire à yah client" in page and f'<option value="{mine}"' in page and f'href="/demande/{mine}"' in page
    assert f'<option value="{other}"' not in page
    path = "/role/yah%20client/message"
    # Sur une de ses tâches : dans l'échange de cette tâche.
    done = send(app_client, path, about=mine, text="Par le mobile d'abord")
    assert (done.status_code, done.headers["location"]) == (303, f"/demande/{mine}?ok=message")
    assert (last(vps, mine)["author"], last(vps, mine)["text"]) == ("personne", "Par le mobile d'abord")
    # Sans tâche : une nouvelle, dont le sujet est la première ligne.
    done = send(app_client, path, about="", text=f"Prépare {'la suite ' * 20}\r\nDétail")
    number = int(done.headers["location"].split("/")[2].split("?")[0])
    made = call(vps, "GET", f"/threads/{number}").json()
    assert (made["author"], made["assignee"], made["kind"], made["channel"]) == ("personne", "yah client", "demande", "page")
    assert made["subject"].startswith("Prépare la suite") and made["subject"].endswith(" la…") and len(made["subject"]) <= 120
    assert made["messages"][0]["text"].endswith("\nDétail") and number in [one for place in ("news", "now") for one in views(vps, "yah client")[place]]
    # Refusé, le texte reste ; une tâche d'un autre rôle ne se vise pas d'ici.
    late = send(app_client, path, about=other, text="Mon <b>texte</b>")
    assert late.status_code == 422 and "ne porte plus cette tâche" in late.text and "Mon &lt;b&gt;texte" in late.text
    assert send(app_client, path, about="", text="  ").status_code == 422 and send(app_client, path, about="x", text="a").status_code == 400
    assert app_client.post(path, data={"text": "a"}, headers=as_person("https://ailleurs.fr")).status_code == 403
    assert "Ses tâches, et lui écrire" in show(app_client, "/edit/harness/role?name=yah%20client").text
