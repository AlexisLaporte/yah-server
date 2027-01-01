"""Une tâche ouverte seule à une personne extérieure à son groupe : un geste de la personne de l'espace, sur le texte qu'elle a sous les yeux.

L'autre lit la demande et ce qui suit son arrivée ; elle y écrit, y répond, et la clôt si elle la porte à deux. Elle n'en voit pas plus : ni le groupe, ni ses agents par leur nom, ni la
demande dont celle-ci est une étape, ni ce qu'elle attend. Ce qu'elle lit et fait passe par humans.py, comme pour un groupe."""
from fastapi import HTTPException

from . import actors, gestures, humans, members, settings, threads, turns
from .locks import CHART, lock
from .moves import CREW, Speaker, join, say, touch


def check(who: Speaker) -> None:
    if not settings.has_places():
        raise HTTPException(404, "ouvrir une seule tâche n'est pas possible ici")
    if not who.is_person or who.channel != "page":
        raise HTTPException(403, "la personne seule, sur sa page, ouvre une tâche à quelqu'un")


def open_to(conn, who: Speaker, account: int, link: int, name: str, number: int, up_to: int) -> dict:
    """`up_to` : le dernier message qu'elle avait sous les yeux ; refusé si la tâche a changé depuis."""
    check(who)
    lock(conn, CHART)
    gestures.begin(conn)
    row = gestures.target(conn, number, who)
    if row["kind"] != "demande" or row["channel"] == "invite":
        raise HTTPException(422, "seule une tâche s'ouvre à quelqu'un, et pas ce que tu as écrit à l'invite d'une session")
    gestures.check_open(row)
    gestures.check_shown(conn, who, row, up_to)
    chart, those = actors.chart(conn), (row["author_key"], row["assignee_key"], row["partner_key"])
    home = {chart.roles[one]["group_name"] for one in those if one in chart.roles} | {row["human_group"]}
    if there := next((one for one in members.members(conn) if one.account == account and one.group in home and one.is_worker), None):
        raise HTTPException(409, f"« {there.name} » est déjà dans « {there.group} »")
    actor_key = humans.seat(conn, account, name)
    humans.check_meeting(conn, row, actor_key)
    if any(one.actor_key == actor_key and one.link == link for one in members.guests_of(conn, number)):
        raise HTTPException(409, f"« {name} » lit déjà cette tâche")
    called = actors.get(conn, actor_key)["name"]
    said = say(conn, number, who, "message", f"J'ouvre cette tâche à « {called} », qui n'est pas du groupe : cette personne en lit la demande et tout ce qui s'y écrit à partir de maintenant, et peut y répondre. "
                                             "Ses mots ne valent pas mon accord.", detail=CREW)
    conn.execute("""INSERT INTO task_guests (thread_id, actor_key, account, link, since) VALUES (%s, %s, %s, %s, nextval('yah_seq'))
                    ON CONFLICT (thread_id, actor_key) DO UPDATE SET link = excluded.link, since = excluded.since, added_at = now(), left_at = NULL""", (number, actor_key, account, link))
    join(conn, number, actor_key, said)
    touch(conn, number, "", (), True)
    return threads.one(conn, number)


def shut(conn, who: Speaker, account: int, number: int) -> dict:
    """Cette personne n'en lit plus rien ; si c'était son tour, il revient à l'agent."""
    check(who)
    return close_to(conn, who, account, number)


def close_to(conn, who: Speaker, account: int, number: int) -> dict:
    lock(conn, CHART)
    gestures.begin(conn)
    left = conn.execute("UPDATE task_guests SET left_at = now() WHERE thread_id = %s AND account = %s AND left_at IS NULL RETURNING actor_key", (number, account)).fetchone()
    if left is None:
        raise HTTPException(404, "cette tâche n'est pas ouverte à cette personne")
    row, name = threads.one(conn, number), actors.get(conn, left["actor_key"])["name"]
    reason = f"« {name} » ne lit plus cette tâche."
    if row["status"] == "ouverte" and left["actor_key"] in (row["assignee_key"], row["partner_key"]):
        turns.let_go(conn, who, row, left["actor_key"], reason)
    else:
        say(conn, number, who, "message", reason, detail=CREW, joins=False)
        touch(conn, number, "", (), True)
    humans.rest(conn, left["actor_key"])
    return threads.one(conn, number)


def is_open_to(row: dict) -> bool:
    """La personne peut-elle l'ouvrir ? `row` : son en-tête ; le reste se dit au geste."""
    return settings.has_places() and row["kind"] == "demande" and row["status"] == "ouverte"
