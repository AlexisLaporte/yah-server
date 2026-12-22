"""Les gestes sur les fils (docs/modele.md) : ouvrir, écrire, ranger, passer, clore, rouvrir, lire.

Chaque geste est un message du fil, signé de son acteur, de sa session, de sa machine et de son canal, qui
viennent du jeton et des en-têtes, jamais du corps. Ce que porte la personne, elle seule le clôt, par la
page (canal `page`, la seule preuve) ou le bandeau du poste (`bandeau`) : sa réponse vaut accord. Ce
qu'elle tape à l'invite d'une session (canal `invite`) n'ouvre qu'une demande à ce rôle, jamais un accord.

Les écritures passent une par une (verrou `threads`) : les repères `seq` sont donc visibles dans leur
ordre, et une relève depuis `since` ne saute aucun fil.
"""
import datetime
from dataclasses import dataclass

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from . import actors, agenda
from .auth import Author
from .documents import check_version, lock
from .ranking import slot
from .rules import PERSON, check_text, key
from .threads import acts_for, missing, one, participants, readable

LOCK = "threads"
CLOSED = ("faite", "abandonnee")


@dataclass(frozen=True)
class Speaker:
    """Qui fait le geste : un rôle actif, ou la personne par la page, le bandeau ou l'invite d'un poste."""
    key: str | None
    channel: str
    machine: str | None
    session: str | None
    # Le rôle de la session où la personne tape à l'invite.
    at_role: str | None = None

    @property
    def is_person(self) -> bool:
        return self.key == PERSON


def begin(conn) -> None:
    lock(conn, LOCK)


def speaker(conn, author: Author, channel: str | None) -> Speaker:
    """Une session parle au nom de son rôle ; `Yah-Channel` dit que la personne parle depuis ce poste.
    Une session du poste pourrait l'imiter, limite connue, dite dans le README."""
    if channel == "bandeau":
        return Speaker(PERSON, "bandeau", author.machine, author.session)
    role = role_of(conn, author)
    if channel == "invite":
        return Speaker(PERSON, "invite", author.machine, author.session, role)
    if channel is not None:
        raise HTTPException(422, "Yah-Channel : « bandeau » ou « invite »")
    return Speaker(role, "session", author.machine, author.session)


def role_of(conn, author: Author) -> str:
    if author.role is None:
        raise HTTPException(409, {"code": "role_required", "message":
                                  "une session sans rôle n'a pas de fils : prends-en un d'abord, par /role <nom>"})
    row = actors.get(conn, key(author.role))
    if row is None or row["status"] != "active":
        raise HTTPException(409, {"code": "role_unknown", "message":
                                  f"« {author.role} » n'est pas un rôle actif de yah : prends-en un autre, par /role <nom>, "
                                  "ou crée-le"})
    return row["name_key"]


# ---------- Ouvrir ----------

@dataclass(frozen=True)
class Opening:
    kind: str
    subject: str
    text: str | None
    actor: str | None = None
    group: str | None = None
    to_all: bool = False
    priority: str | None = None
    blocking: bool = False
    due: datetime.date | None = None
    reminders: list[datetime.date] | None = None
    ref: str | None = None
    owner: str | None = None
    options: list[str] | None = None
    about: str | None = None
    queue: str | None = None
    after: int | None = None
    is_placed: bool = False


def active(conn, name: str) -> str:
    row = actors.get(conn, key(name))
    if row is None:
        raise HTTPException(404, f"acteur inconnu : « {name} »")
    if row["status"] != "active":
        raise HTTPException(409, f"« {row['name']} » est archivé : il ne reçoit rien")
    return row["name_key"]


def addressees(conn, who: Speaker, wish: Opening) -> tuple[list[str], str | None]:
    """(les destinataires, le porteur d'une demande)."""
    if wish.actor is not None:
        target = active(conn, wish.actor)
        if target == who.key and wish.kind == "info":
            raise HTTPException(422, "une info à soi-même : ouvre plutôt une demande, elle entre dans tes files")
        return [target], target if wish.kind == "demande" else None
    chart = actors.chart(conn)
    if wish.to_all:
        if wish.kind == "demande":
            raise HTTPException(422, "à tout le monde : une info seulement ; une demande a un porteur")
        found = [row["name_key"] for row in conn.execute("SELECT name_key FROM actors WHERE status = 'active'").fetchall()]
    else:
        if not conn.execute("SELECT 1 FROM projects WHERE name = %s AND status = 'active'", (wish.group,)).fetchone():
            raise HTTPException(404, f"groupe inconnu ou archivé : « {wish.group} »")
        found = [row["name_key"] for row in chart.of_group(wish.group)]
        if wish.kind == "demande":
            lead = chart.lead_of(wish.group)
            if lead is None:
                raise HTTPException(422, f"le groupe « {wish.group} » n'a pas de manager à qui la confier")
            if lead == who.key:
                raise HTTPException(422, f"tu es le manager du groupe « {wish.group} » : confie-la à l'un de ses rôles")
            return [lead], lead
    found = [one_ for one_ in found if one_ != who.key]
    if not found:
        raise HTTPException(422, "personne à qui l'envoyer")
    return found, None


def open_thread(conn, who: Speaker, wish: Opening) -> dict:
    if who.channel == "bandeau":
        raise HTTPException(422, "la personne n'ouvre pas de fil depuis le bandeau : elle répond, clôt ou rouvre")
    receivers, assignee = addressees(conn, who, wish)
    is_mine = assignee is not None and assignee == (who.at_role or who.key)
    if who.channel == "invite" and not (is_mine and wish.actor is not None):
        raise HTTPException(422, "à l'invite d'une session, la personne ouvre une demande au rôle de cette session")
    if wish.queue is not None and (not is_mine or wish.owner is not None):
        raise HTTPException(422, "queue : seulement pour une demande à soi, sans owner ; ailleurs, son porteur la range")
    if wish.owner is not None and not is_mine:
        raise HTTPException(422, "owner : seulement pour une demande à soi, qu'une personne extérieure doit faire avancer")
    if wish.reminders and not is_mine:
        raise HTTPException(422, "reminders : seulement pour une demande à soi ; ailleurs, son porteur les pose")
    reminders = check_dates({"assignee_key": assignee, "due": None, "reminders": [], "queue": None}, wish.due, wish.reminders,
                            wish.queue)
    if wish.is_placed and wish.queue is None:
        raise HTTPException(422, "after va avec queue")
    if wish.text is None and not is_mine:
        raise HTTPException(422, "text : obligatoire, sauf pour une demande à soi")
    if wish.text is not None:
        check_text(wish.text, "texte du message")
    queue = wish.queue or ("now" if is_mine and wish.owner is None else None)
    number = conn.execute("SELECT nextval('yah_seq') AS id").fetchone()["id"]
    rank = None if queue is None else place(conn, assignee, queue, number, wish.after, not wish.is_placed)
    dest = "actor" if wish.actor is not None else "all" if wish.to_all else "group"
    check_about(conn, who.key, assignee, wish.about)
    conn.execute(
        """INSERT INTO threads (id, kind, author_key, channel, dest_kind, dest_key, dest_group, assignee_key, subject,
                                status, queue, rank, priority, blocking, due, reminders, ref, owner, options, about)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (number, wish.kind, who.key, who.channel, dest, receivers[0] if dest == "actor" else None, wish.group, assignee,
         wish.subject, "ouverte" if assignee else None, queue, rank, wish.priority, wish.blocking, wish.due, reminders, wish.ref,
         wish.owner, None if wish.options is None else Jsonb(wish.options), wish.about))
    say(conn, number, who, "message", wish.text, number=number)
    for actor_key in receivers:
        # Ce que la personne vient de taper est déjà sous les yeux de la session.
        join(conn, number, actor_key, number if is_mine else 0)
    return one(conn, number)


def check_dates(row: dict, due: datetime.date | None, reminders: list[datetime.date] | None, queue: str | None) -> list[datetime.date]:
    """Les rappels de la demande `row` une fois ces dates posées (`reminders` : None s'ils ne changent pas ; `queue` :
    la file où on la range, s'il y en a une), triés et sans doublon."""
    kept = row["reminders"] if reminders is None else sorted(set(reminders))
    if kept and row["assignee_key"] == PERSON:
        raise HTTPException(422, "reminders : pas sur une demande que porte la personne, elle est déjà dans sa boîte")
    first = agenda.first_day()
    if late := [one for one in kept if one not in row["reminders"] and one < first]:
        raise HTTPException(422, f"reminders : le {said(late[0])} est passé, ou son heure ({agenda.MORNING} h) ; le premier jour possible est le {said(first)}")
    if kept and due and kept[-1] > due:
        raise HTTPException(422, f"le rappel du {said(kept[-1])} tombe après l'échéance du {said(due)}")
    if queue == "later" and not kept and due and agenda.notice(due) < first:
        raise HTTPException(422, f"à rendre le {said(due)}, elle reviendrait aussitôt : une demande rangée en « plus tard » revient "
                                 f"{agenda.NOTICE_DAYS} jours avant son échéance. Pose un rappel d'ici là, change l'échéance, "
                                 "ou laisse-la en « maintenant »")
    return kept


def said(day: datetime.date) -> str:
    return day.strftime("%d/%m/%Y")


def check_about(conn, author_key: str | None, assignee: str | None, about: str | None, but: int = 0) -> None:
    if about is None:
        return
    first = conn.execute("""SELECT id FROM threads WHERE author_key = %s AND assignee_key = %s AND about = %s
                            AND status = 'ouverte' AND id <> %s""", (author_key, assignee, about, but)).fetchone()
    if first is not None:
        raise HTTPException(409, {"code": "about_open", "id": first["id"],
                                  "message": f"une demande ouverte porte déjà sur « {about} »"})


# ---------- Écrire, ranger, clore ----------

def say(conn, thread_id: int, who: Speaker, kind: str, text: str | None = None, choice: int | None = None,
        detail: dict | None = None, number: int | None = None, joins: bool = True) -> int:
    """Ajoute un message ou un geste au fil ; qui le fait en devient participant, sauf `joins` faux."""
    row = conn.execute(
        """INSERT INTO thread_messages (id, thread_id, kind, author_key, channel, machine, session, text, choice, detail)
           VALUES (coalesce(%s, nextval('yah_seq')), %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (number, thread_id, kind, who.key, who.channel, who.machine, who.session, text, choice,
         None if detail is None else Jsonb(detail))).fetchone()
    # Qui arrive dans un fil en écrivant a lu ce qui précède ; un participant garde ce qu'il n'a pas lu.
    if joins and who.key is not None:
        join(conn, thread_id, who.key, row["id"])
    return row["id"]


def join(conn, thread_id: int, actor_key: str, up_to: int) -> None:
    conn.execute("INSERT INTO thread_reads (thread_id, actor_key, message_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                 (thread_id, actor_key, up_to))


def touch(conn, thread_id: int, sets: str = "", params: tuple = (), is_new_version: bool = False) -> None:
    """Un nouveau repère ; un geste qui change l'état du fil lui donne aussi une nouvelle version."""
    version = ", version = version + 1" if is_new_version else ""
    conn.execute(f"UPDATE threads SET seq = nextval('yah_seq'), changed_at = now(){version}{sets and ', ' + sets} WHERE id = %s",
                 (*params, thread_id))


def target(conn, number: int, who: Speaker) -> dict:
    """Le fil sur lequel porte un geste. Le bandeau ne vaut la personne que sur la machine de la session qui
    lui parle, celle qui a ouvert le fil ; et si une autre machine lui a passé la demande, la page seule."""
    row = one(conn, number)
    if who.channel == "invite":
        raise HTTPException(422, "Yah-Channel « invite » n'ouvre qu'une demande : POST /threads")
    if who.channel == "bandeau":
        asking = conn.execute(
            """SELECT machine FROM thread_messages WHERE thread_id = %s AND (id = thread_id OR (kind = 'passee' AND %s))""",
            (row["id"], row["assignee_key"] == PERSON)).fetchall()
        if any(one_["machine"] != who.machine for one_ in asking):
            raise HTTPException(403, "bandeau : seulement depuis la machine où la demande est née, et si aucune autre ne l'a "
                                     "passée ; ailleurs, la page /boite")
    return row


def check_open(row: dict) -> None:
    if row["kind"] == "info":
        raise HTTPException(409, f"le fil {row['id']} est une info : elle se lit, elle ne se range ni ne se clôt")
    if row["status"] != "ouverte":
        raise HTTPException(409, f"la demande {row['id']} est {row['status'].replace('ee', 'ée')}")


def check_shown(conn, who: Speaker, row: dict, up_to: int | None) -> None:
    """La personne répond à ce qu'elle a lu : son accord ne couvre pas un message arrivé depuis."""
    if not who.is_person:
        return
    if up_to is None:
        raise HTTPException(422, "upTo : le dernier message que la personne avait sous les yeux")
    if conn.execute("""SELECT 1 FROM thread_messages WHERE thread_id = %s AND id > %s AND author_key IS DISTINCT FROM %s
                       LIMIT 1""", (row["id"], up_to, who.key)).fetchone():
        raise HTTPException(409, {"code": "thread_moved", "message":
                                  "la demande a changé depuis que tu l'as lue : relis-la, puis réponds"})


def check_carrier(chart: actors.Chart, row: dict, who: Speaker, gesture: str) -> None:
    if acts_for(chart, who.key, row["assignee_key"]):
        return
    if row["assignee_key"] == PERSON:
        raise HTTPException(403, f"seule la personne peut {gesture} cette demande, par la page /boite ou le bandeau du poste")
    raise HTTPException(403, f"seul « {row['assignee_name']} », qui la porte, ou un manager au-dessus de lui peut "
                             f"{gesture} cette demande")


def write(conn, who: Speaker, number: int, text: str | None, choice: int | None, up_to: int | None = None) -> dict:
    row = target(conn, number, who)
    if choice is not None:
        return answer(conn, who, row, text, choice, up_to)
    if text is None:
        raise HTTPException(422, "text : obligatoire sans choice")
    check_text(text, "texte du message")
    chart = actors.chart(conn)
    if row["kind"] == "demande":
        check_open(row)
    members = participants(conn, [row["id"]])[row["id"]]
    if not any(acts_for(chart, who.key, member) for member in members):
        raise HTTPException(403, f"le fil {row['id']} n'est ni à toi ni à un rôle sous toi")
    if row["dest_kind"] in ("group", "all") and row["kind"] == "info" and not acts_for(chart, who.key, row["author_key"]):
        raise HTTPException(409, "cette info est partie à plusieurs : réponds à son auteur par un nouveau fil")
    say(conn, row["id"], who, "message", text)
    touch(conn, row["id"])
    return one(conn, row["id"])


def answer(conn, who: Speaker, row: dict, text: str | None, choice: int, up_to: int | None) -> dict:
    """Le porteur retient une des réponses proposées : c'est le résultat de la demande, qui est close."""
    check_open(row)
    check_shown(conn, who, row, up_to)
    if not row["options"] or choice >= len(row["options"]):
        raise HTTPException(422, "choice : le rang d'une des options de la demande")
    return finish(conn, who, row, "faite", text or row["options"][choice], choice)


def close(conn, who: Speaker, number: int, status: str, result: str, expected: int, up_to: int | None = None) -> dict:
    row = target(conn, number, who)
    check_open(row)
    check_shown(conn, who, row, up_to)
    check_version(expected, row["version"])
    return finish(conn, who, row, status, result)


def finish(conn, who: Speaker, row: dict, status: str, result: str, choice: int | None = None) -> dict:
    check_text(result, "résultat")
    chart = actors.chart(conn)
    is_withdrawn = status == "abandonnee" and acts_for(chart, who.key, row["author_key"])
    if not is_withdrawn:
        check_carrier(chart, row, who, "clore")
    number = say(conn, row["id"], who, status, result, choice)
    if who.is_person:
        # Elle répond au fil qu'elle a sous les yeux ; une session, elle, accuse par `read` le corps qu'elle lit.
        advance(conn, row["id"], who.key, number)
    touch(conn, row["id"], "status = %s, closed_at = now(), queue = NULL, rank = NULL, reminders = '{}'", (status,), True)
    return one(conn, row["id"])


def signer(conn, author: Author) -> Speaker:
    """Qui archive un rôle depuis un poste : son rôle s'il en a un d'actif, sinon personne en particulier."""
    row = None if author.role is None else actors.get(conn, key(author.role))
    return Speaker(row["name_key"] if row and row["status"] == "active" else None, "session", author.machine, author.session)


def give_back(conn, who: Speaker, role_keys: list[str], reason: str) -> None:
    """Les demandes ouvertes des rôles qu'on archive reviennent à leurs auteurs, abandonnées."""
    begin(conn)
    rows = conn.execute("SELECT id FROM threads WHERE status = 'ouverte' AND assignee_key = ANY(%s) ORDER BY id",
                        (role_keys,)).fetchall()
    for row in rows:
        say(conn, row["id"], who, "abandonnee", reason)
        touch(conn, row["id"], "status = 'abandonnee', closed_at = now(), queue = NULL, rank = NULL, reminders = '{}'", (), True)


def reopen(conn, who: Speaker, number: int, text: str) -> dict:
    """Elle repart en nouvelle chez son porteur."""
    row = target(conn, number, who)
    if row["status"] not in CLOSED:
        raise HTTPException(409, f"le fil {row['id']} n'est pas une demande close")
    check_text(text, "raison")
    chart = actors.chart(conn)
    if not (acts_for(chart, who.key, row["author_key"]) or acts_for(chart, who.key, row["assignee_key"])):
        raise HTTPException(403, "seuls l'auteur et le porteur d'une demande la rouvrent, ou un manager au-dessus d'eux")
    active(conn, row["assignee_name"])
    check_about(conn, row["author_key"], row["assignee_key"], row["about"], row["id"])
    say(conn, row["id"], who, "rouverte", text)
    touch(conn, row["id"], "status = 'ouverte', closed_at = NULL", (), True)
    return one(conn, row["id"])


@dataclass(frozen=True)
class Change:
    """Ce que demande un PATCH ; `given` nomme les champs présents, un champ présent à None l'efface."""
    given: frozenset[str]
    queue: str | None = None
    after: int | None = None
    priority: str | None = None
    blocking: bool | None = None
    due: datetime.date | None = None
    reminders: list[datetime.date] | None = None
    ref: str | None = None
    owner: str | None = None
    assignee: str | None = None
    starred: bool | None = None


# Ce que la personne change elle-même, sur la page d'une demande que porte un rôle.
ARRANGED = frozenset({"queue", "priority", "due", "reminders"})


def change(conn, who: Speaker, number: int, wish: Change, expected: int) -> dict:
    if who.channel == "bandeau":
        raise HTTPException(403, "le bandeau sert à répondre : ranger, dater ou retirer l'étoile se fait sur la page de la demande")
    row = target(conn, number, who)
    check_open(row)
    check_version(expected, row["version"])
    chart = actors.chart(conn)
    is_author = who.key == row["author_key"]
    if "blocking" in wish.given and not is_author:
        raise HTTPException(403, "blocking : seul l'auteur de la demande le pose et le retire")
    is_arranged = who.channel == "page" and wish.given <= ARRANGED
    if not is_arranged and (wish.given & {"queue", "after", "reminders", "owner", "assignee"}
                            or (wish.given - {"blocking", "starred"} and not is_author)):
        check_carrier(chart, row, who, "ranger ou passer")
    if "assignee" in wish.given:
        return pass_on(conn, who, row, wish)
    if "starred" in wish.given:
        if wish.given != {"starred"}:
            raise HTTPException(422, "starred va seul")
        return star(conn, who, row, wish.starred)
    if row["starred"] and wish.queue == "later" and not who.is_person:
        raise HTTPException(409, "la personne tient à cette demande (étoile) : elle reste en « maintenant » ; dis-lui ce qui te bloque")
    if "owner" in wish.given and wish.owner is not None and wish.given & {"queue", "after"}:
        raise HTTPException(422, "owner : la demande attend une personne extérieure, elle n'est dans aucune file")
    if "owner" in wish.given and wish.owner is None and row["owner"] is not None and wish.queue is None:
        raise HTTPException(422, "owner retiré : dire dans quelle file la demande revient (queue)")
    if row["owner"] is not None and "owner" not in wish.given and wish.given & {"queue", "after"}:
        raise HTTPException(422, f"la demande attend « {row['owner']} » : retirer owner pour la ranger")
    sets = {name: getattr(wish, name) for name in ("priority", "blocking", "due", "ref", "owner") if name in wish.given}
    if wish.given & {"queue", "due", "reminders"}:
        kept = check_dates(row, wish.due if "due" in wish.given else row["due"],
                           (wish.reminders or []) if "reminders" in wish.given else None,
                           wish.queue or (row["queue"] if "reminders" in wish.given else None))
        if "reminders" in wish.given:
            sets["reminders"] = kept
    if wish.given & {"queue", "after"}:
        queue = wish.queue or row["queue"]
        if queue is None:
            raise HTTPException(422, "after : dire aussi dans quelle file (queue)")
        if queue != row["queue"] or "after" in wish.given:
            sets |= {"queue": queue, "rank": place(conn, row["assignee_key"], queue, row["id"], wish.after,
                                                   "after" not in wish.given, row["starred"])}
    elif wish.owner is not None:
        sets |= {"queue": None, "rank": None}
    told = arranged(sets)
    if who.key != row["assignee_key"] and ((who.is_person and told) or told.get("queue") or "reminders" in told):
        # La personne n'entre pas dans le fil pour autant : ses messages n'iront pas dans sa boîte.
        say(conn, row["id"], who, "rangee", detail=told, joins=not who.is_person)
    touch(conn, row["id"], ", ".join(f"{name} = %s" for name in sets), tuple(sets.values()), True)
    return one(conn, row["id"])


def arranged(sets: dict) -> dict:
    """Ce qu'un autre que son porteur vient de changer, pour que le fil le dise."""
    def shown(value: object) -> object:
        return value.isoformat() if isinstance(value, datetime.date) else [one.isoformat() for one in value] if isinstance(value, list) else value
    return {name: shown(value) for name, value in sets.items() if name in ARRANGED}


def star(conn, who: Speaker, row: dict, on: bool) -> dict:
    """La personne tient à cette demande : elle va en « maintenant », devant les autres. Une session ne pose
    l'étoile que parce que la personne le lui a dit, et le fil garde qui l'a posée ; la personne seule la retire."""
    if row["assignee_key"] == PERSON:
        raise HTTPException(422, "starred : une demande que porte la personne est déjà dans sa boîte")
    if not who.is_person:
        if not on:
            raise HTTPException(403, "starred : la personne seule retire son étoile, sur la page de la demande")
        # L'auteur n'y suffit pas : il ferait passer ses demandes devant chez un autre, qui ne pourrait les ranger.
        check_carrier(actors.chart(conn), row, who, "marquer")
    if row["starred"] == on:
        return row
    sets: dict[str, object] = {"starred": on}
    if on and row["owner"] is None and row["queue"] != "now":
        sets |= {"queue": "now", "rank": place(conn, row["assignee_key"], "now", row["id"], None, True, True)}
    # La personne n'entre pas dans le fil pour autant : ses messages n'iront pas dans sa boîte.
    say(conn, row["id"], who, "rangee", detail={"starred": on}, joins=not who.is_person)
    touch(conn, row["id"], ", ".join(f"{name} = %s" for name in sets), tuple(sets.values()), True)
    return one(conn, row["id"])


def pass_on(conn, who: Speaker, row: dict, wish: Change) -> dict:
    if wish.given != {"assignee"}:
        raise HTTPException(422, "assignee va seul : passée, la demande arrive en nouvelle chez son porteur, qui la range")
    receiver = active(conn, wish.assignee)
    if receiver == row["assignee_key"]:
        raise HTTPException(422, f"« {row['assignee_name']} » la porte déjà")
    if receiver == PERSON and row["author_key"] == PERSON:
        raise HTTPException(422, "cette demande vient de la personne : clos-la, ou ouvre une demande à la personne")
    check_about(conn, row["author_key"], receiver, row["about"])
    name = actors.get(conn, receiver)["name"]
    say(conn, row["id"], who, "passee", detail={"from": row["assignee_name"], "to": name})
    join(conn, row["id"], receiver, 0)
    # Ses rappels la suivent, sauf chez la personne : elle est déjà dans sa boîte.
    touch(conn, row["id"], "assignee_key = %s, queue = NULL, rank = NULL, owner = NULL, reminders = %s",
          (receiver, [] if receiver == PERSON else row["reminders"]), True)
    return one(conn, row["id"])


def place(conn, actor_key: str, queue: str, number: int, after: int | None, is_last: bool, starred: bool = False) -> int:
    """Le rang du fil dans la file de cet acteur : à la fin, ou après le fil `after` (None : en tête). Les
    demandes étoilées passent devant : un rang ne classe un fil que parmi celles de sa sorte."""
    queued = conn.execute("""SELECT id, rank, starred FROM threads WHERE assignee_key = %s AND queue = %s AND id <> %s
                             ORDER BY rank, id""", (actor_key, queue, number)).fetchall()
    others = [row for row in queued if row["starred"] == starred]
    if is_last:
        at = len(others)
    elif after is None:
        at = 0
    elif any(row["id"] == after and row["starred"] != starred for row in queued):
        at = len(others) if starred else 0
    else:
        at = next((i for i, row in enumerate(others, 1) if row["id"] == after), None)
        if at is None:
            raise HTTPException(422, f"after : {after} n'est pas une autre demande de cette file")
    rank, moved = slot([row["rank"] for row in others], at)
    for row, new in zip(others, moved or []):
        touch(conn, row["id"], "rank = %s", (new,))
    return rank


def read(conn, who: Speaker, number: int, up_to: int) -> dict:
    """L'accusé : le corps est entré dans le contexte jusqu'à ce message. Un manager qui lit le fil d'un
    rôle sous lui n'en est pas un destinataire : rien n'est noté."""
    row = target(conn, number, who)
    found = conn.execute("SELECT thread_id FROM thread_messages WHERE id = %s", (up_to,)).fetchone()
    if found is None or found["thread_id"] != row["id"]:
        raise HTTPException(422, f"upTo : {up_to} n'est pas un message du fil {row['id']}")
    if not readable(conn, actors.chart(conn), [row], who.key):
        raise missing(number)
    if advance(conn, row["id"], who.key, up_to):
        touch(conn, row["id"])
    return one(conn, row["id"])


def advance(conn, thread_id: int, actor_key: str, up_to: int) -> bool:
    return bool(conn.execute("""UPDATE thread_reads SET message_id = %s, at = now()
                                WHERE thread_id = %s AND actor_key = %s AND message_id < %s""",
                             (up_to, thread_id, actor_key, up_to)).rowcount)
