"""Les étapes d'une demande (docs/modele.md, « Les étapes ») : qui les ajoute, leur ordre, et ce que leur avancée dit au
porteur de l'ensemble.

Une étape est une demande ordinaire, avec son porteur et ses files ; `part_of` est le numéro de son ensemble, une demande qui
n'est pas elle-même une étape. `starts_after` est l'étape qu'elle attend : tant qu'il est là, elle reste en « plus tard ».
Appelé par gestures.py, dans la transaction du geste."""
from datetime import date

from fastapi import HTTPException

from .actors import Chart
from .moves import Speaker, arrival, is_pressing, join, place, say, touch
from .rules import PERSON
from .threads import acts_for, one, select

YAH = Speaker(None, "etapes", None, None)


def named(row: dict) -> str:
    return f"n° {row['id']} « {row['subject']} »"


def of(conn, number: int) -> list[dict]:
    """Les étapes encore ouvertes de cette demande."""
    return select(conn, "t.part_of = %s AND t.status = 'ouverte'", (number,), "t.id")


# ---------- Découper ----------

def whole_for(conn, chart: Chart, who: Speaker, number: int) -> dict:
    """La demande que `who` découpe, par son numéro ou celui d'une de ses étapes."""
    row = one(conn, number)
    if row["part_of"] is not None:
        row = one(conn, row["part_of"])
    if row["kind"] != "demande" or row["status"] != "ouverte":
        raise HTTPException(409, f"partOf : le fil {row['id']} n'est pas une demande ouverte")
    if row["assignee_key"] == PERSON:
        raise HTTPException(422, "partOf : une demande que porte la personne ne se découpe pas")
    if not (who.is_person or acts_for(chart, who.key, row["assignee_key"]) or any(each["assignee_key"] == who.key for each in of(conn, row["id"]))):
        raise HTTPException(403, f"partOf : seuls le porteur de la demande {row['id']}, un manager au-dessus de lui et ceux qui en "
                                 "portent une étape y ajoutent une étape")
    return row


def awaited(conn, whole: dict, number: int | None, step: int | None = None) -> int | None:
    """L'étape à attendre avant de démarrer ; None si elle est déjà finie."""
    if number is None:
        return None
    row = first = one(conn, number)
    if first["part_of"] != whole["id"]:
        raise HTTPException(422, f"startsAfter : {number} n'est pas une étape de la demande {whole['id']}")
    if first["status"] == "abandonnee":
        raise HTTPException(409, f"startsAfter : l'étape {first['id']} est abandonnée, elle ne finira pas")
    while row is not None:
        if row["id"] == step:
            raise HTTPException(422, f"startsAfter : l'étape {first['id']} attend déjà celle-ci, aucune des deux ne démarrerait")
        row = None if row["starts_after"] is None else one(conn, row["starts_after"])
    return first["id"] if first["status"] == "ouverte" else None


def check_carrier(assignee_key: str | None) -> None:
    if assignee_key is None:
        raise HTTPException(422, "partOf : une étape est une demande, pas une info")
    if assignee_key == PERSON:
        raise HTTPException(422, "partOf : la personne ne porte pas d'étape ; le rôle qui la porte lui pose sa question")


def follow(conn, whole: dict, step: int) -> None:
    """Le porteur de l'ensemble suit cette étape : il la lit, et sait si elle est abandonnée ou si on y écrit."""
    last = conn.execute("SELECT max(id) AS id FROM thread_messages WHERE thread_id = %s", (step,)).fetchone()["id"]
    join(conn, step, whole["assignee_key"], last)


def attach(conn, chart: Chart, who: Speaker, row: dict, given: dict) -> dict:
    """Range une demande ouverte dans un ensemble, l'en sort (part_of None), ou change ce qu'elle attend."""
    if who.key != row["author_key"] and not (who.is_person or acts_for(chart, who.key, row["assignee_key"]) or
                                             row["part_of"] and acts_for(chart, who.key, one(conn, row["part_of"])["assignee_key"])):
        raise HTTPException(403, "partOf : seuls l'auteur et le porteur de la demande, celui de son ensemble, ou un manager au-dessus d'eux")
    if "part_of" in given and given["part_of"] is None:
        if given.get("starts_after") is not None:
            raise HTTPException(422, "startsAfter va avec partOf")
        leave(conn, row)
        return one(conn, row["id"])
    if given.get("part_of", row["part_of"]) is None:
        raise HTTPException(422, "startsAfter : la demande n'est l'étape de rien ; dire aussi partOf")
    whole = whole_for(conn, chart, who, given.get("part_of", row["part_of"]))
    check_carrier(row["assignee_key"])
    if whole["id"] == row["id"] or of(conn, row["id"]):
        raise HTTPException(422, f"partOf : la demande {row['id']} a elle-même des étapes, et une étape n'en a pas")
    if whole["id"] != row["part_of"]:
        if row["starts_after"] is not None:
            start(conn, row, "Elle change d'ensemble : elle n'attend plus d'étape.")
        touch(conn, row["id"], "part_of = %s", (whole["id"],), True)
        follow(conn, whole, row["id"])
    if "starts_after" in given:
        wait(conn, who, one(conn, row["id"]), awaited(conn, whole, given["starts_after"], row["id"]))
    return one(conn, row["id"])


def wait(conn, who: Speaker, row: dict, first: int | None) -> None:
    if first is None:
        if row["starts_after"] is not None:
            start(conn, row, "Elle n'attend plus d'autre étape : à faire maintenant.")
        return
    if row["owner"] is not None or row["starred"]:
        raise HTTPException(409, "startsAfter : la demande attend une personne extérieure, ou la personne y tient (étoile) ; elle ne peut pas attendre une étape")
    if who.key != row["assignee_key"]:
        say(conn, row["id"], who, "rangee", f"Elle attend maintenant l'étape n° {first}.", detail={"queue": "later"}, joins=not who.is_person)
    touch(conn, row["id"], "queue = 'later', rank = %s, starts_after = %s",
          (place(conn, row["assignee_key"], "later", row["id"], None, True), first), True)


def leave(conn, row: dict) -> None:
    """L'étape redevient une demande à part."""
    if row["starts_after"] is not None:
        start(conn, row, "Elle n'est plus une étape : à faire maintenant.")
    touch(conn, row["part_of"] or row["id"])
    touch(conn, row["id"], "part_of = NULL", (), True)


# ---------- Avancer ----------

def start(conn, row: dict, why: str) -> None:
    """L'étape démarre : elle arrive en « maintenant » chez son porteur, à lire s'il ne l'a pas écrite lui-même."""
    say(conn, row["id"], YAH, "rangee", why, detail={"queue": "now"})
    if row["author_key"] != row["assignee_key"]:
        conn.execute("UPDATE thread_reads SET message_id = 0, at = now() WHERE thread_id = %s AND actor_key = %s", (row["id"], row["assignee_key"]))
    touch(conn, row["id"], "queue = %s, rank = %s, starts_after = NULL",
          arrival(conn, row["assignee_key"], row["id"], is_pressing(row), row["starred"]), True)


def check_closed(conn, row: dict) -> None:
    """Une demande ne se clôt pas en laissant des étapes derrière elle."""
    if left := of(conn, row["id"]):
        raise HTTPException(409, {"code": "steps_open", "ids": [each["id"] for each in left], "message":
                                  f"{len(left)} étape{'s' if len(left) > 1 else ''} encore ouverte{'s' if len(left) > 1 else ''} : "
                                  f"{', '.join(map(named, left))} ; les finir, les abandonner ou les sortir d'abord"})


def settle(conn, who: Speaker, row: dict, status: str) -> None:
    """Une étape vient d'être close : celles qui l'attendaient démarrent, et le porteur de l'ensemble sait quand tout est fini."""
    if row["part_of"] is None:
        return
    whole = one(conn, row["part_of"])
    following = [each for each in of(conn, whole["id"]) if each["starts_after"] == row["id"]]
    if status == "faite":
        for each in following:
            start(conn, each, f"L'étape {named(row)} est finie : à toi.")
    if whole["status"] != "ouverte":
        return
    if status == "abandonnee" and following:
        tell(conn, whole, f"L'étape {named(row)} est abandonnée. {', '.join(map(named, following))} l'attendai{'en' if len(following) > 1 else ''}t et ne "
                          "démarrera pas seule : fais-la démarrer, ou abandonne-la.", {"stuck": row["id"]})
    elif not of(conn, whole["id"]) and who.key != whole["assignee_key"]:
        tell(conn, whole, "Toutes ses étapes sont closes : à toi de conclure.", {"done": True}, comes_back=True)


def tell(conn, whole: dict, text: str, detail: dict, comes_back: bool = False) -> None:
    """Un mot de yah au porteur de l'ensemble ; `comes_back` : la demande revient de « plus tard » en « maintenant »."""
    say(conn, whole["id"], YAH, "rangee", text, detail=detail)
    if comes_back and whole["queue"] == "later":
        touch(conn, whole["id"], "queue = 'now', rank = %s", (place(conn, whole["assignee_key"], "now", whole["id"], None, False, whole["starred"]),), True)
    else:
        touch(conn, whole["id"])


def tell_late(conn, today: date) -> int:
    """Les étapes dont l'échéance est passée, dites une fois au porteur de l'ensemble."""
    rows = select(conn, """t.status = 'ouverte' AND t.part_of IS NOT NULL AND t.due < %s
                           AND NOT EXISTS (SELECT 1 FROM thread_messages m WHERE m.thread_id = t.part_of
                                           AND m.detail @> jsonb_build_object('late', t.id, 'due', t.due))""", (today,), "t.id")
    told = 0
    for row in rows:
        whole = one(conn, row["part_of"])
        if whole["assignee_key"] != row["assignee_key"]:
            tell(conn, whole, f"L'étape {named(row)}, chez « {row['assignee_name']} », devait être finie le {row['due']:%d/%m}.",
                 {"late": row["id"], "due": row["due"].isoformat()})
            told += 1
    return told


def passed(conn, whole: dict) -> None:
    """L'ensemble vient de changer de porteur : le nouveau suit ses étapes."""
    for each in of(conn, whole["id"]):
        follow(conn, whole, each["id"])
        conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE id = %s", (each["id"],))
