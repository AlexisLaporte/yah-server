"""La page « Entre vous » (between.py) : les personnes à qui l'on est lié, et ce qu'on se demande."""
from .rules import key
from .ui import CSS, bar, crumbs, esc, when

HOME = "/personnes"
STATES = {"a_relire": "attend ta relecture", "recue": "envoyée", "transmise": "envoyée", "faite": "faite", "refusee": "refusée", "retiree": "retirée"}
CLOSED_SHOWN = 10
STYLE = """
main { gap: 28px; } section > h2 { margin: 0 0 6px; font-size: 17px; } .asked p { margin: 0; }
blockquote { margin: 6px 0 10px; padding: 2px 0 2px 12px; border-left: 3px solid var(--mute, #999); overflow-wrap: anywhere; }
blockquote b, blockquote span { display: block; } blockquote span { margin-top: 4px; white-space: pre-wrap; }
form.stack > * + *, form + form { margin-top: 12px; } summary { font-weight: 600; padding: 8px 0; }
.code { font: 600 22px/1.4 ui-monospace, monospace; letter-spacing: .04em; user-select: all; }
.next { border: 1px solid var(--bd); border-radius: 14px; padding: 14px 16px; overflow-wrap: anywhere; } .next p { margin: 0; } .next .btn { margin-top: 12px; min-height: 44px; padding-block: 10px; }
.asked { padding: 12px 0; } .asked .actions { flex-wrap: wrap; }
"""


def page(me, people: list[dict], asked: list[dict], names: dict[int, str], roles: list[str], note: str, code: str, draft: dict, following: dict[int, str]) -> str:
    """`following` : ce qui manque encore avec chaque personne, avant tout groupe commun (between.next_of)."""
    open_ = [one for one in asked if one["closed_at"] is None]
    received = [one for one in open_ if one["dest"] == me.account]
    review = [one for one in open_ if one["status"] == "a_relire"]
    sent = [one for one in open_ if one["author"] == me.account and one["status"] != "a_relire"]
    closed = sorted((one for one in asked if one["closed_at"] is not None), key=lambda one: one["closed_at"], reverse=True)[:CLOSED_SHOWN]
    body = "".join([
        *(following_step(one, following[one["id"]]) for one in people if one["id"] in following),
        block("On te demande", received, lambda one: received_item(one, names, roles)),
        block("À relire avant l'envoi", review, lambda one: review_item(one, names)),
        write(people, draft) if people else "",
        block("Tu as demandé", sent, lambda one: sent_item(one, names)),
        block("Terminées", closed, lambda one: closed_item(one, names, me.account)),
        *(person(one, roles) for one in people), invite(code, bool(people))])
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>Entre vous · yah</title><meta name="theme-color" content="#101011"><style>{CSS}{STYLE}</style></head><body>
{bar("", me.name)}
<main class="narrow">{crumbs(("Ton compte", "/compte"), ("Entre vous", None))}<h1>Entre vous</h1>{note}{body}</main></body></html>"""


def following_step(one: dict, step: str) -> str:
    name = esc(one["name"])
    if step == "attendre":
        return (f'<section class="next"><h2>Il reste une étape, chez {name}</h2><p>{name} doit te faire entrer dans un groupe, depuis sa page « Groupes ». '
                'Tu n\'as rien à faire : le groupe s\'affichera sur « <a href="/a-faire"><u>Pour moi</u></a> ».</p></section>')
    return (f'<section class="next"><h2>{name} ne voit encore aucun de tes groupes</h2><p>Vous êtes liés, mais rien ne s\'affiche chez {name} tant que tu ne l\'as pas fait entrer dans un groupe.</p>'
            f'<a class="btn primary" href="/groupes?avec={one["id"]}">Faire entrer {name} dans un groupe</a></section>')


def block(title: str, rows: list[dict], item) -> str:
    return f'<section><h2>{title}</h2><ul class="items">{"".join(f"<li class=\"asked\">{item(one)}</li>" for one in rows)}</ul></section>' if rows else ""


def quote(one: dict) -> str:
    return f'<blockquote><b>{esc(one["title"])}</b>{f"<span>{esc(one["text"])}</span>" if one["text"] else ""}</blockquote>'


def due(one: dict) -> str:
    return f' · pour le {one["due"]:%d/%m/%Y}' if one["due"] else ""


def button(gesture: str, said: str, kind: str = "") -> str:
    return f'<button class="btn {kind}" name="gesture" value="{gesture}" type="submit">{said}</button>'


def gestures(one: dict, inside: str) -> str:
    return f'<form class="stack" method="post" action="{HOME}/geste"><input type="hidden" name="id" value="{one["id"]}">{inside}</form>'


def received_item(one: dict, names: dict[int, str], roles: list[str]) -> str:
    name, wanted = esc(names[one["author"]]), one["dest_role"]
    passed = f'<p class="small muted">Passée à « {esc(one["passed_to"])} ».</p>' if one["handed_at"] else ""
    choices = "".join(f'<option{" selected" if key(role) == wanted else ""}>{esc(role)}</option>' for role in roles)
    hand = (f'<details><summary>Passer à un de tes agents</summary>{gestures(one, f"<select class=\"field\" name=\"role\" aria-label=\"Agent\">{choices}</select><div class=\"actions\">{button('passer', 'Passer')}</div>")}'
            '</details>') if roles and not one["handed_at"] else ""
    return (f'<p class="small muted">{name} · {when(one["sent_at"])}{due(one)}{f" · pour « {esc(wanted)} »" if wanted else ""}</p>{quote(one)}{passed}'
            + gestures(one, f'<input class="field" name="result" placeholder="Un mot de réponse, si tu veux" aria-label="Réponse">'
                            f'<div class="actions">{button("faite", "Faite", "primary")}{button("refusee", "Refuser")}</div>') + hand)


def review_item(one: dict, names: dict[int, str]) -> str:
    return (f'<p class="small muted">« {esc(one["author_role"])} » veut demander à {esc(names[one["dest"]])}{due(one)}. Rien n\'est parti.</p>{quote(one)}'
            + gestures(one, f'<div class="actions">{button("laisser_partir", "Envoyer", "primary")}{button("retirer", "Ne pas envoyer")}</div>'))


def sent_item(one: dict, names: dict[int, str]) -> str:
    return (f'<p class="small muted">À {esc(names[one["dest"]])} · {when(one["sent_at"])}{due(one)}</p>{quote(one)}'
            + (gestures(one, f'<div class="actions">{button("retirer", "Retirer")}</div>') if one["status"] == "recue" else ""))


def closed_item(one: dict, names: dict[int, str], me: int) -> str:
    who = f'À {names[one["dest"]]}' if one["author"] == me else f'De {names[one["author"]]}'
    return f'<p class="small muted">{esc(who)} · {STATES[one["status"]]} · {when(one["closed_at"])}</p>{quote(one)}' + (
        f'<p>Réponse : <span style="white-space: pre-wrap">{esc(one["result"])}</span></p>' if one["result"] else "") + (
        gestures(one, f'<div class="actions">{button("rendre", f"Donner la réponse à « {esc(one['author_role'])} »")}</div>')
        if one["author"] == me and one["author_role"] and one["status"] in ("faite", "refusee") else "")


def write(people: list[dict], draft: dict) -> str:
    chosen = draft.get("dest", "")
    to = "".join(f'<option value="{one["id"]}"{" selected" if str(one["id"]) == chosen else ""}>{esc(one["name"])}</option>' for one in people)
    theirs = "".join(f"<option>{esc(role)}</option>" for role in sorted({role for one in people for role in one["theirs"]}))
    pick = (f'<label class="stack" style="gap: 4px">Pour un de ses agents, si tu veux<select class="field" name="role"><option value="">La personne</option>{theirs}</select></label>'
            if theirs else "")
    return f"""<section><h2>Demander</h2><form class="stack" method="post" action="{HOME}/demander">
<label class="stack" style="gap: 4px">À<select class="field" name="dest">{to}</select></label>
<label class="stack" style="gap: 4px">Quoi, en une ligne<input class="field" name="title" maxlength="120" required value="{esc(draft.get("title", ""))}"></label>
<label class="stack" style="gap: 4px">Le détail, si besoin<textarea class="field" name="text" rows="3">
{esc(draft.get("text", ""))}</textarea></label>
<label class="stack" style="gap: 4px">Pour quand, si besoin<input class="field" type="date" name="due" value="{esc(draft.get("due", ""))}"></label>{pick}
<p class="small muted">Ses assistants peuvent lire ce que tu lui écris.</p>
<div class="actions"><button class="btn primary" type="submit">Envoyer</button></div></form></section>"""


def person(one: dict, roles: list[str]) -> str:
    name, link = esc(one["name"]), f'<input type="hidden" name="link" value="{one["link"]}">'
    boxes = "".join(f'<label><input type="checkbox" name="role" value="{esc(role)}"{" checked" if key(role) in one["given"] else ""}> {esc(role)}</label>' for role in roles)
    opened = (f'<details><summary>Tes agents que {name} peut nommer ({len(one["given"])})</summary><form class="stack" method="post" action="{HOME}/ouvrir">{link}{boxes}'
              f'<p class="small muted">Ses demandes passent toujours par toi d\'abord.</p><div class="actions"><button class="btn" type="submit">Enregistrer</button></div></form></details>'
              if roles else "")
    return (f'<section><h2>{name}</h2>{opened}<details><summary>Couper le lien</summary><form class="stack" method="post" action="{HOME}/couper">{link}'
            f'<p class="small muted">Vous ne pourrez plus rien vous demander. Ce qui attend encore est retiré. Chacun sort des groupes de l\'autre, et ce qu\'il y portait est rendu. C\'est définitif : refaire le lien ne rend ni les groupes ni les tâches.</p><div class="actions"><button class="btn danger" type="submit">Couper</button></div></form></details></section>')


def invite(code: str, has_people: bool) -> str:
    given = (f'<p>Donne ce code à la personne, de vive voix ou par message. Il sert une fois, pendant sept jours, et ne s\'affichera plus.</p><p class="code">{esc(code)}</p>' if code else
             f'<form method="post" action="{HOME}/inviter"><button class="btn" type="submit">Créer un code à donner</button></form>')
    return f"""<section><h2>{"Se lier à une autre personne" if has_people else "Se lier à quelqu'un"}</h2>{given}
<form class="stack" method="post" action="{HOME}/rejoindre"><label class="stack" style="gap: 4px">Ou saisis le code qu'on t'a donné
<input class="field" name="code" autocomplete="off" autocapitalize="none" spellcheck="false" required placeholder="xxxx-xxxx-xxxx"></label>
<div class="actions"><button class="btn" type="submit">Se lier</button></div></form></section>"""
