"""Une demande à deux : un humain et un agent la portent, et yah dit à qui est le tour.

`assignee_key` est celui dont c'est le tour, `partner_key` l'autre : elle est donc dans la file, ou la boîte, de qui doit agir, et chez l'autre en attente.
L'agent qui la porte donne le tour à un humain, avec ce qu'il attend de lui ; la réponse de l'humain le lui rend, et c'est elle qui le réveille. L'humain
seul la clôt. Un humain : la personne de l'espace, ou celui d'un groupe (humans.py).

Avec `settings.has_delegates()`, la demande a un responsable et un délégué (threads.duty) : le délégué rend aussi le tour à un rôle, et la clôt lui-même quand
c'est son tour ; le responsable lit le résultat, et peut la rouvrir.
"""
import datetime

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from . import actors, agenda, gestures, humans, members, settings, steps
from .moves import CREW, Speaker, arrival, is_pressing, join, say, touch
from .rules import PERSON, check_text
from .threads import one

HANDED = ("Non, fais-le toi. Tu portes cette tâche seul désormais : fais-la, puis clos-la. Si tu n'en as pas les droits, confie-la à une session qui les a, avant de "
          "revenir vers la personne. Cette réponse vaut pour ce que la tâche décrit, rien de plus.")
# Ajouté avec YAH_DELEGATES : ce que lit une session ne change pas avant.
NOT_OTHERS = " Ce qu'une autre personne y a écrit n'en fait pas partie."
DELEGATED = ("Je te confie cette tâche, et j'en réponds toujours : fais-la, puis clos-la avec le résultat. S'il te faut une décision, rends-moi le tour. Cette réponse vaut "
             "pour ce que la tâche décrit, hors ce qu'une autre personne y a écrit, et rien de plus.")

TAKEN = "Je reprends cette tâche ; la personne n'a pas répondu ici : "
TAKEN_AFTER_HER = "Je reprends cette tâche ; la personne a écrit ici depuis, sans rendre le tour : "


def is_human(conn, actor_key: str) -> bool:
    return actor_key == PERSON or gestures.is_human(conn, actor_key)


def give(conn, who: Speaker, number: int, name: str, text: str, expected: int, options: list[str] | None = None,
         on: datetime.date | None = None) -> dict:
    """L'agent qui la porte donne le tour à cet humain, qui la porte désormais avec lui. `options` : les réponses qu'il lui propose, pour ce tour seulement.
    `on` : le jour avant lequel la personne n'a rien à y faire, un rendez-vous par exemple (gestures.put_off)."""
    row = gestures.target(conn, number, who)
    gestures.check_open(row)
    gestures.check_version(expected, row["version"])
    if who.key != row["assignee_key"]:
        raise HTTPException(403, "turn : seul celui qui porte la demande donne le tour")
    receiver = gestures.active(conn, name)
    if receiver == who.key:
        raise HTTPException(422, "turn : c'est déjà ton tour")
    if not is_human(conn, receiver) and not (settings.has_delegates() and receiver in (row["author_key"], row["partner_key"])):
        raise HTTPException(422, f"turn : « {name} » n'est ni un humain, ni celui qui t'a confié la demande ; à un autre rôle, elle se passe (assignee)"
                            if settings.has_delegates() else f"turn : « {name} » n'est pas un humain ; à un autre rôle, la demande se passe (assignee)")
    if row["partner_key"] not in (None, receiver):
        raise HTTPException(409, f"turn : la demande est déjà à deux, avec « {row['partner_name']} »")
    if receiver == PERSON and row["part_of"] is not None:
        steps.check_carrier(receiver)
    steps.check_closed(conn, row)
    if on is not None and (receiver != PERSON or on <= agenda.today()):
        raise HTTPException(422, "when, avec turn : un jour à venir, et pour « personne » seulement")
    return swap(conn, who, row, receiver, text, who.key, opens=row["partner_key"] is None and is_human(conn, receiver), options=options, on=on)


def has_written(conn, number: int) -> int | None:
    """Le dernier mot de la personne dans ce fil depuis le dernier passage de tour : un message, sans le rendre."""
    return conn.execute("""SELECT max(id) AS id FROM thread_messages WHERE thread_id = %(id)s AND author_key = %(person)s AND text IS NOT NULL
                           AND id > (SELECT max(id) FROM thread_messages WHERE thread_id = %(id)s AND kind = 'passee')""", {"id": number, "person": PERSON}).fetchone()["id"]


def take_back(conn, who: Speaker, number: int, reason: str, expected: int) -> dict:
    """L'agent reprend le tour qu'il a lui-même donné à la personne : sa question n'a plus lieu d'être. Ce n'est pas une réponse d'elle, et le texte le dit ;
    il retrouve la tâche telle qu'avant sa question, ni plus ni moins. Si elle y a écrit depuis, il le lit d'abord."""
    row = gestures.target(conn, number, who)
    gestures.check_open(row)
    gestures.check_version(expected, row["version"])
    if row["assignee_key"] != PERSON or row["partner_key"] != who.key:
        raise HTTPException(403, "turn : tu ne reprends que le tour que tu as donné à la personne")
    last = conn.execute("SELECT author_key FROM thread_messages WHERE thread_id = %s AND kind = 'passee' ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
    if last is None or last["author_key"] != who.key:
        raise HTTPException(403, "turn : ce n'est pas toi qui lui as donné ce tour, elle seule le rend")
    check_text(reason, "texte du message")
    written = has_written(conn, row["id"])
    if written and conn.execute("SELECT 1 FROM thread_reads WHERE thread_id = %s AND actor_key = %s AND message_id >= %s", (row["id"], who.key, written)).fetchone() is None:
        raise HTTPException(409, "turn : la personne a écrit dans cette demande depuis ta question : lis-le (outil send, action read), puis décide")
    say(conn, row["id"], who, "message", (TAKEN_AFTER_HER if written else TAKEN) + reason, detail={"taken": True})
    touch(conn, row["id"], "assignee_key = %s, partner_key = %s, queue = %s, rank = %s, reminders = '{}', options = NULL",
          (who.key, PERSON, *arrival(conn, who.key, row["id"], is_pressing(row), row["starred"])), True)
    return one(conn, row["id"])


def give_back(conn, who: Speaker, row: dict, text: str, keeps: bool = True) -> dict:
    """L'humain répond : le tour revient à l'agent. `keeps` faux : l'humain s'en va, l'agent la porte seul."""
    return swap(conn, who, row, row["partner_key"], text, row["assignee_key"] if keeps else None, more={} if keeps else CREW)


def hand_over(conn, who: Speaker, number: int, text: str | None, up_to: int) -> dict:
    """« Non, fais-le toi » : la personne rend une tâche à l'agent qui la lui confiait. Il la porte seul désormais, et c'est lui qui la clôt."""
    row = gestures.target(conn, number, who)
    gestures.check_open(row)
    if not who.is_person or row["assignee_key"] != PERSON:
        raise HTTPException(403, "la personne seule rend une tâche qu'elle porte")
    gestures.check_shown(conn, who, row, up_to)
    if row["options"] and row["partner_key"] is None:
        raise HTTPException(409, "c'est une question : choisis une réponse, ou écris-la")
    agent = actors.get(conn, row["partner_key"] or row["author_key"]) if row["partner_key"] or row["author_key"] else None
    if agent is None or agent["kind"] != "role" or agent["status"] != "active":
        raise HTTPException(409, "aucun agent en service ne t'a confié cette tâche : confie-la à celui que tu choisis")
    handed = HANDED + (NOT_OTHERS if settings.has_delegates() else "")
    return swap(conn, who, row, agent["name_key"], f"{text}\n\n{handed}" if text else handed, None)


def delegate(conn, who: Speaker, number: int, name: str, text: str | None, up_to: int | None) -> dict:
    """La personne confie à ce rôle une tâche qu'elle porte : il la fait et la clôt, elle en répond toujours."""
    row = gestures.target(conn, number, who)
    gestures.check_open(row)
    if not who.is_person or row["assignee_key"] != PERSON:
        raise HTTPException(403, "la personne seule confie une tâche qu'elle porte")
    # Confier donne son accord à ce que la tâche décrit : pas aux mots d'un autre.
    if row["author_key"] not in (None, PERSON) and is_human(conn, row["author_key"]):
        raise HTTPException(403, "c'est une autre personne qui l'a écrite : passe-la à un agent, avec tes mots")
    gestures.check_shown(conn, who, row, up_to)
    if row["options"] and row["partner_key"] is None:
        raise HTTPException(409, "c'est une question : choisis une réponse, ou écris-la")
    receiver = gestures.active(conn, name)
    if is_human(conn, receiver):
        raise HTTPException(422, "choisis l'agent qui la fera")
    return swap(conn, who, row, receiver, f"{text}\n\n{DELEGATED}" if text else DELEGATED, PERSON)


def swap(conn, who: Speaker, row: dict, receiver: str, text: str, partner: str | None, opens: bool = False, options: list[str] | None = None,
         on: datetime.date | None = None, more: dict | None = None) -> dict:
    """`opens` : ce message garde la clé de cet humain, qui la porte à partir de là ; il n'en lit pas l'avant (humans.py).
    `more` : ce que le message dit de plus (moves.CREW)."""
    check_text(text, "texte du message")
    gestures.check_about(conn, row["author_key"], receiver, row["about"], row["id"])
    humans.check_meeting(conn, row, receiver)
    # Ouverte à cette personne seule, la tâche ne se confie dans aucun groupe.
    group = None if any(one.actor_key == receiver for one in members.guests_of(conn, row["id"])) else gestures.human_group(conn, who, receiver)
    say(conn, row["id"], who, "passee", text, detail={"from": row["assignee_name"], "to": actors.get(conn, receiver)["name"], "turn": True,
                                                      **({"opens": receiver} if opens else {}), **(more or {})})
    join(conn, row["id"], receiver, 0)
    touch(conn, row["id"], "assignee_key = %s, partner_key = %s, queue = %s, rank = %s, owner = NULL, reminders = %s, starts_after = NULL, options = %s, human_group = coalesce(%s, human_group)",
          (receiver, partner, *arrival(conn, receiver, row["id"], is_pressing(row), row["starred"]), [on] if on else [], Jsonb(options) if options else None, group), True)
    return one(conn, row["id"])


def check_closer(conn, who: Speaker, row: dict, is_withdrawn: bool) -> None:
    """À deux, l'humain la clôt, à son tour ou non ; une session retire celle qu'elle a écrite, et, déléguée, clôt celle dont c'est le tour."""
    if row["partner_key"] is None or is_withdrawn or who.key in (row["assignee_key"], row["partner_key"]) and is_human(conn, who.key):
        return
    has_turn, is_paired = is_human(conn, row["assignee_key"]), is_human(conn, row["partner_key"])
    can_close = settings.has_delegates()
    # Entre deux rôles, qu'aucun humain ne clorait, la règle vaut même éteinte.
    if not has_turn and (can_close or not is_paired):
        return gestures.check_carrier(actors.chart(conn), row, who, "clore")
    human = row["assignee_name"] if has_turn else row["partner_name"]
    if can_close:
        raise HTTPException(403, f"c'est le tour de « {human} » : sa réponse te le rendra, et tu la clôras alors"
                            + (" ; si tu n'attends plus rien d'elle, reprends-le (turn : ton propre nom)" if row["assignee_key"] == PERSON and who.key == row["partner_key"] else ""))
    raise HTTPException(403, f"à deux, c'est « {human} » qui la clôt : dis que ta part est finie en lui donnant le tour")


def partner_after(conn, row: dict, receiver: str) -> str | None:
    """Une demande à deux passée à un autre rôle garde son humain ; passée autrement, elle n'est plus à deux."""
    partner = row["partner_key"]
    if partner == receiver:
        raise HTTPException(422, "elle est à deux avec lui : donne-lui le tour (turn)")
    return partner if partner is not None and is_human(conn, partner) and not is_human(conn, receiver) else None


def leave(conn, who: Speaker, actor_key: str, reason: str, group: str) -> None:
    """Cet humain quitte ce groupe : l'agent garde seul ce qu'ils portaient à deux."""
    rows = conn.execute("""SELECT id, assignee_key FROM threads WHERE status = 'ouverte' AND human_group = %s AND partner_key IS NOT NULL
                           AND %s IN (assignee_key, partner_key) ORDER BY id""", (group, actor_key)).fetchall()
    for row in rows:
        let_go(conn, who, one(conn, row["id"]), actor_key, reason)


def let_go(conn, who: Speaker, row: dict, actor_key: str, reason: str) -> None:
    """L'agent garde seul cette tâche, que cet humain portait avec lui."""
    if row["assignee_key"] == actor_key:
        give_back(conn, who, row, reason, keeps=False)
    else:
        say(conn, row["id"], who, "message", reason, detail=CREW, joins=False)
        touch(conn, row["id"], "partner_key = NULL", (), True)
