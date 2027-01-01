"""Ce qu'un récapitulatif dit à une personne (post.py) : les demandes qu'on lui donne, son tour sur une demande à deux, les réponses et les résultats sur ce
qu'elle a demandé. Jamais ses propres gestes, ni ce que des rôles se disent, ni ce que yah écrit lui-même. Le titre, ce qui a changé, qui, et l'adresse ;
aucun texte d'échange ni de résultat. Ce qu'un humain d'un groupe y lit vient de humans.news, avec les limites de sa page.
"""
import re
from dataclasses import dataclass

from . import settings
from .mask import masked
from .rules import PERSON
from .space import here
from .ui import esc

# Ce qui vient d'arriver attend l'heure suivante : la personne y répond le plus souvent avant.
SETTLE_MIN = 15
SHOWN = 30
KEPT_IN = re.compile(r"\bconfidentie", re.IGNORECASE)


@dataclass(frozen=True)
class Line:
    title: str
    said: str
    who: str
    path: str
    # Elle doit agir ; sinon, c'est une réponse ou un résultat.
    is_to_do: bool
    # D'où elle vient, quand ce n'est pas de son propre espace.
    where: str = ""


def titled(subject: str) -> str:
    """Le titre, tel qu'il peut sortir de yah."""
    return "Une tâche confidentielle" if KEPT_IN.search(subject) else masked(subject)


def newest(conn, settled: bool = False) -> int:
    """Le dernier message de cet espace ; `settled` : le dernier qui ait assez attendu."""
    row = conn.execute("SELECT id FROM thread_messages WHERE NOT %s OR at <= now() - make_interval(mins => %s) ORDER BY id DESC LIMIT 1", (settled, SETTLE_MIN)).fetchone()
    return row["id"] if row else 0


def said_of(number: int, kind: str, detail: dict | None, is_to_do: bool, is_question: bool = False) -> str:
    """Ce qui a changé, en deux mots."""
    if not is_to_do:
        return {"faite": "Faite", "abandonnee": "Abandonnée"}.get(kind, "Réponse")
    if number:
        return "Question" if is_question else "Nouvelle tâche"
    if kind == "passee":
        return "À ton tour" if (detail or {}).get("turn") else "Passée à toi"
    return {"rouverte": "Rouverte"}.get(kind, "Nouveau message")


def news(conn, after: int, upto: int) -> list[Line]:
    """Pour la personne de cet espace, ce qui est arrivé dans ]after, upto] et qu'elle n'a ni lu, ni traité, ni vu clore. Une ligne par demande : son
    ouverture si elle lui a été écrite, sinon son passage chez elle, sinon le dernier changement."""
    rows = conn.execute("""
        SELECT DISTINCT ON (t.id) t.id, t.subject, t.options, t.blocking, t.priority, m.id = t.id AND NOT EXISTS (SELECT 1 FROM thread_messages p WHERE p.thread_id = t.id AND p.kind = 'passee') AS is_new, m.kind, m.detail, m.channel, a.name, t.assignee_key = %(me)s AS is_to_do
        FROM thread_messages m JOIN threads t ON t.id = m.thread_id LEFT JOIN actors a ON a.name_key = m.author_key
        WHERE m.id > %(after)s AND m.id <= %(upto)s AND t.kind = 'demande' AND m.channel NOT IN ('conversion', 'rappel', 'etapes') AND m.author_key IS DISTINCT FROM %(me)s
          AND (t.assignee_key = %(me)s AND t.status = 'ouverte' AND m.kind IN ('message', 'passee', 'rouverte')
               OR t.author_key = %(me)s AND t.assignee_key IS DISTINCT FROM %(me)s AND t.channel <> 'invite' AND (m.kind = 'message' OR m.kind = t.status))
          AND NOT EXISTS (SELECT 1 FROM thread_reads r WHERE r.thread_id = t.id AND r.actor_key = %(me)s AND r.message_id >= m.id)
          AND NOT EXISTS (SELECT 1 FROM thread_messages h WHERE h.thread_id = t.id AND h.author_key = %(me)s AND h.id > m.id)
        ORDER BY t.id, is_new DESC, m.kind = 'passee' DESC, m.id DESC""", {"me": PERSON, "after": after, "upto": upto}).fetchall()
    rows.sort(key=lambda row: (not row["is_to_do"], not row["blocking"], row["priority"] or "P4", row["id"]))
    return [Line(titled(row["subject"]), said_of(row["is_new"], row["kind"], row["detail"], row["is_to_do"], bool(row["options"])), row["name"] or ("yah" if row["channel"] == "page" else "une session sans rôle"),
                 f"{here().prefix}/boite/{row['id']}", row["is_to_do"]) for row in rows]


# ---------- L'e-mail ----------

@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    html: str


def letter(lines: list[Line]) -> Letter:
    count, origin = len(lines), settings.origin()
    shown, more = lines[:SHOWN], count - SHOWN
    parts = [(title, [one for one in shown if one.is_to_do == wanted]) for title, wanted in (("Pour toi", True), ("Réponses à tes demandes", False))]
    stop = f"{origin}/compte#courriel"
    why = "Un e-mail par heure au plus, seulement s'il y a du nouveau."
    text, html = [], []
    for title, those in parts:
        if not those:
            continue
        text += [title, ""]
        html.append(f'<h2 style="margin:24px 0 4px;font-size:15px">{esc(title)}</h2>')
        for one in those:
            facts = " · ".join(filter(None, (one.said, one.who, one.where)))
            text += [f"- {one.title}", f"  {facts}", f"  {origin}{one.path}", ""]
            html.append(f'<p style="margin:0;padding:10px 0;overflow-wrap:anywhere;border-bottom:1px solid #e0e0e0"><a href="{esc(origin + one.path)}" style="color:#1f6dba;font-weight:600;text-decoration:none">'
                        f'{esc(one.title)}</a><br><span style="color:#5f5f5d;font-size:13px">{esc(facts)}</span></p>')
    if more > 0:
        rest = f"Et {more} autre{'s' if more > 1 else ''}"
        text += [f"{rest} : {origin}/a-faire", ""]
        html.append(f'<p style="margin:12px 0"><a href="{origin}/a-faire" style="color:#1f6dba">{rest}</a></p>')
    text += ["--", why, f"Arrêter ces e-mails : {stop}"]
    return Letter(f"yah : {count} tâche{'s' if count > 1 else ''} à voir", "\n".join(text),
                  '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>'
                  '<body style="margin:0;padding:24px 16px;background:#ffffff;color:#252423;font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif">'
                  f'<div style="max-width:560px;margin:0 auto"><b style="font-size:18px">yah</b>{"".join(html)}'
                  f'<p style="margin:28px 0 0;color:#5f5f5d;font-size:13px">{why} <a href="{stop}" style="color:#5f5f5d">Arrêter ces e-mails</a></p></div></body></html>')
