"""Inviter une personne dans un groupe, et son arrivée : le rendu seul. Les gestes et le lien sont ailleurs ; un lien refusé ne dit jamais pourquoi."""
from datetime import datetime

from . import settings
from .ui import CSS, bar, crumbs, esc, project_link, tinted

# Une seule phrase pour un lien fini, annulé, déjà servi ou ouvert par un autre compte : la page n'apprend rien à qui l'essaie.
REFUSED = "Ce lien ne fonctionne pas. Demande un lien neuf à la personne qui te l'a envoyé."
WILL_READ = "Cette personne pourra lire le brief et l'en-cours du groupe, les titres des tâches, et ce qui s'écrit après son arrivée."
GRANTS = """<ul class="grants"><li>Le brief et l'en-cours du groupe, en entier.</li>
<li>Les titres des tâches et qui les porte, sauf pour celles venues d'un autre groupe : là, seulement l'état et qui les porte.</li>
<li>À partir de son arrivée : le texte des demandes, des résultats, et ce que les agents du groupe s'écrivent.</li>
<li>De ce que tu demandes toi-même à un agent : l'état et qui le porte, jamais tes mots. Sauf si la tâche lui est confiée, est à deux avec cette personne, ou vient d'elle.</li></ul>"""
STYLE = """
.grants { margin: 0; padding-left: 18px; display: grid; gap: 6px; font-size: 14px; }
.asking { display: grid; gap: 10px; max-width: 60ch; } .asking p { margin: 0; } .asking .row { display: flex; flex-wrap: wrap; gap: 10px; }
.asking .field { flex: 1 1 220px; min-height: 44px; font-size: 16px; } .asking .btn { min-height: 44px; } .asking summary { min-height: 40px; display: flex; align-items: center; color: var(--mute); cursor: pointer; }
.guest { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 4px 16px; padding: 10px 0; border-bottom: 1px solid var(--hair); }
.guest > div { min-width: 0; overflow-wrap: anywhere; } .guest b, .guest > div > span { display: block; } .guest .btn { min-height: 44px; }
.guest summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; color: var(--mute); } .guest details[open] { flex-basis: 100%; } .guest details p { margin: 0 0 10px; }
"""
ARRIVAL = """
main.arrival { max-width: 460px; gap: 18px; padding-top: 48px; } .arrival p { margin: 0; font-size: 16px; } .arrival h1 { overflow-wrap: anywhere; }
.arrival .btn { min-height: 48px; padding-block: 10px; } .arrival .field { min-height: 48px; font-size: 16px; } .arrival form { display: grid; gap: 14px; } .arrival label { display: grid; gap: 6px; } [hidden] { display: none !important; }
.link { font: 14px/1.5 var(--mono); overflow-wrap: anywhere; user-select: all; background: var(--card); border-radius: 10px; padding: 12px 14px; }
"""


def day(at: datetime) -> str:
    return at.astimezone(settings.timezone()).strftime("%d/%m/%Y à %H:%M")


# ---------- Côté de la personne qui invite ----------

def asking(group: str, address: str = "") -> str:
    return f"""<form class="asking" method="post" action="/groupes/invitations"><input type="hidden" name="group" value="{esc(group)}">
<p class="small muted">{WILL_READ} Les agents du groupe pourront lui confier des tâches sans que tu les relises.</p>
<details class="small"><summary>Ce qu'elle verra, en détail ›</summary>{GRANTS}</details>
<div class="row"><input class="field" type="email" name="address" required maxlength="254" autocomplete="off" value="{esc(address)}" placeholder="Son adresse e-mail" aria-label="L'adresse e-mail de la personne à inviter"><button class="btn primary" type="submit">Inviter</button></div></form>"""


def section(group: str, people: list[dict]) -> str:
    """Les personnes d'un groupe, sur sa page. `people` : {id, name | address, state: "invitee" | "entree", at, until, device}, `at` et `until` des dates ;
    `id` : le compte d'une personne entrée, le numéro d'une invitation."""
    return f'<section><div class="head"><h2>Personnes</h2></div>{"".join(guest(group, one) for one in people)}<div style="padding-top: 14px">{asking(group)}</div></section>'


def guest(group: str, one: dict) -> str:
    if one["state"] == "invitee":
        return (f'<div class="guest"><div><b>{esc(one["address"])}</b><span class="small muted">invitée, jusqu\'au {day(one["until"])}</span></div>'
                f'<form method="post" action="/groupes/invitations/annuler"><input type="hidden" name="id" value="{esc(one["id"])}"><button class="btn" type="submit">Annuler</button></form></div>')
    device = f' · {esc(one["device"])}, d\'après son navigateur' if one.get("device") else ""
    return (f'<div class="guest"><div><b>{esc(one["name"])}</b><span class="small muted">entrée le {day(one["at"])}{device}</span></div>'
            f'<details><summary>Retirer…</summary><form method="post" action="/groupes/membres"><input type="hidden" name="account" value="{esc(one["id"])}"><input type="hidden" name="group" value="{esc(group)}"><input type="hidden" name="from" value="equipe">'
            f'<p class="small">{esc(one["name"])} ne verra plus rien de ce groupe. Ses tâches ouvertes reviennent à qui les avait demandées.</p>'
            f'<button class="btn danger" name="gesture" value="retirer" type="submit">Retirer son accès</button></form></details></div>')


def inviting(me, group: str | None, body: str) -> str:
    """Une page de l'inviteur, hors de son espace : elle ramène à celle du groupe."""
    back = f"{project_link(group)}?voir=equipe" if group else "/equipe"
    return page("Inviter", f"""{bar("equipe", me.name)}<main class="narrow">{crumbs(("Groupes", "/equipe"), *([(group, back)] if group else []), ("Inviter", None))}{body}
<div class="actions"><a class="btn" href="{esc(back)}">{"Revenir au groupe" if group else "Mes groupes"}</a></div></main>""")


def refused(me, group: str, address: str, said: str) -> str:
    """L'invitation n'a pas pu se faire : `said` dit pourquoi, et l'adresse tapée reste."""
    return inviting(me, group, f"<h1>Inviter dans {esc(group)}</h1>{said}{asking(group, address)}")


def made(me, group: str, address: str, link: str, until: datetime) -> str:
    """Le lien, montré cette seule fois."""
    return inviting(me, group, f"""<div><h1>Envoie ce lien</h1><p class="lead">Pour {esc(address)}, dans {esc(group)}. yah ne l'envoie pas : c'est à toi de le faire. <b>Envoie-le par un autre moyen que cette adresse e-mail</b>, un message sur son téléphone par exemple.</p></div>
<p class="link" id="link" style="margin: 0">{esc(link)}</p><div class="actions"><button class="btn primary" id="copy" type="button" hidden>Copier le lien</button><span class="small" id="copied" role="status"></span></div>
<ul class="grants"><li>Il marche jusqu'au {day(until)}.</li><li>Il ne sert qu'une fois, et seulement pour cette adresse.</li><li>Il ne sera plus montré : si tu le perds, invite à nouveau cette adresse.</li></ul>""")


# ---------- Côté de la personne invitée ----------

def arriving(title: str, body: str) -> str:
    return page(title, f'<header class="bar"><span class="brand">yah</span></header><main class="narrow arrival">{body}</main>')


def landing() -> str:
    """Le même texte pour tous : invitation.js lit le secret du lien, puis montre qui invite et où, ou la phrase de refus."""
    return arriving("Invitation", f"""<p id="wait" role="status" hidden>Un instant…</p>
<section id="invited" hidden><h1><span id="inviter"></span> t'invite dans <span id="group"></span></h1>
<p style="margin-top: 14px">yah est l'endroit où ce groupe suit ses tâches, entre personnes et agents.</p>
<p class="muted" style="margin: 14px 0 22px">Tu vas créer ton compte, ou te connecter, avec l'adresse e-mail pour laquelle ce lien est fait, puis ajouter un second moyen de prouver que c'est toi.</p>
<a class="btn primary block" id="enter" href="/invitation">Entrer</a></section>
<section id="refused" hidden><h1>Invitation</h1><p style="margin-top: 14px">{REFUSED}</p></section>
<section id="lost" hidden><h1>Invitation</h1><p style="margin: 14px 0 22px">yah ne répond pas pour l'instant. Attends un peu, puis réessaie.</p><button class="btn primary block" id="again" type="button">Réessayer</button></section>
<noscript><h1>Invitation</h1><p>Cette page a besoin de JavaScript : ouvre le lien dans un autre navigateur.</p></noscript>""")


def refused_link() -> str:
    """La même phrase, quand le refus vient après la connexion."""
    return arriving("Invitation", f"<h1>Invitation</h1><p>{REFUSED}</p>")


def naming(inviter: str, group: str, color: str | None = None, name: str = "", said: str = "") -> str:
    return arriving("Ton nom", f"""<h1>Comment t'appelles-tu ?</h1>{said}<form method="post" action="/invitation/nom">
<label><span>Ton nom, tel que {esc(inviter)} et les agents de <b{tinted(color)}>{esc(group)}</b> le verront</span><input class="field" name="name" required maxlength="40" autocomplete="name" value="{esc(name)}"></label>
<button class="btn primary block" type="submit">Entrer dans le groupe {esc(group)} de {esc(inviter)}</button></form>""")


def page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>{esc(title)} · yah</title><meta name="theme-color" content="#101011"><script src="/invitation.js" defer></script><style>{CSS}{STYLE}{ARRIVAL}</style></head><body>
{body}</body></html>"""
