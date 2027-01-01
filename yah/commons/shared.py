"""Un projet que des personnes partagent, avec les sessions qu'elles y font entrer : une même liste de tâches. Ses pages : projects_page.py ; l'outil
des sessions : tools/project.py.

1. Celle qui crée le projet y ajoute des personnes à qui elle est liée ; chacune en sort quand elle veut. Couper le lien l'en sort aussi.
2. Chacune y fait entrer ses propres rôles, un par un. Tous les membres voient leur nom, et rien d'autre de son espace.
   Une session peut créer un projet pour sa personne, et y faire entrer d'autres de ses rôles tant qu'elle y est seule (create_by, seat) :
   jamais une autre personne, ni un rôle quand quelqu'un d'autre y est.
3. Dans le projet, une session écrit des tâches sans relecture, pour tous ses membres ; son nom y est.
4. Une tâche écrite par quelqu'un d'autre pour une session attend la personne de cette session : elle seule la lui confie (to_hand), et la session
   ne la voit pas avant. Le reste du projet, elle le lit, cité.
5. Qui porte une tâche en change l'état ; qui l'a écrite la retire.

Le texte d'une autre personne ne vaut jamais accord.
"""
import datetime
from dataclasses import dataclass

from fastapi import HTTPException

from ..rules import Refused, check_text, is_line, key
from . import links

NAME_MAX, TITLE_MAX, LINE_MAX = 80, links.TITLE_MAX, 200
PROJECTS_MAX, PEOPLE_MAX, OPEN_MAX = 20, 20, 200
# Ce que les sessions d'une personne peuvent écrire en un jour dans un projet, et avoir d'ouvert chez une même autre personne.
SESSION_DAY_MAX, SESSION_WAITING_MAX = 40, 10
CLOSED_SHOWN = 30
OPEN, CLOSED = ("a_faire", "en_cours", "en_attente"), ("faite", "refusee", "retiree")


@dataclass(frozen=True)
class Actor:
    """Qui agit, ou qui porte : une personne, ou une de ses sessions."""
    account: int
    role: str | None = None

    @classmethod
    def session(cls, account: int, role: str | None) -> "Actor":
        """Une session, jamais lue comme la personne : sans rôle, elle est refusée."""
        if not role or not role.strip():
            raise HTTPException(403, "une session sans rôle n'est dans aucun projet")
        return cls(account, role)


@dataclass(frozen=True)
class New:
    title: str
    carrier: Actor
    text: str | None = None
    due: datetime.date | None = None


# ---------- Le projet et ses membres ----------

def create(conn, me: int, name: str) -> int:
    if not is_line(name, NAME_MAX):
        raise Refused(f"le nom du projet tient en une ligne de {NAME_MAX} caractères")
    if conn.execute("SELECT count(*) AS n FROM projects WHERE author = %s AND closed_at IS NULL", (me,)).fetchone()["n"] >= PROJECTS_MAX:
        raise HTTPException(429, f"{PROJECTS_MAX} projets ouverts au plus")
    number = conn.execute("INSERT INTO projects (name, author) VALUES (%s, %s) RETURNING id", (name, me)).fetchone()["id"]
    conn.execute("INSERT INTO members (project_id, account_id) VALUES (%s, %s)", (number, me))
    return number


def create_by(conn, me: Actor, name: str, roles: list[str]) -> int:
    """Une session crée un projet au nom de sa personne ; elle y entre, avec ces rôles."""
    if any(key(one["name"]) == key(name) for one in listed(conn, Actor(me.account))):
        raise Refused("ta personne a déjà un projet ouvert de ce nom")
    number = create(conn, me.account, name)
    seat_roles(conn, me.account, number, [me.role, *roles])
    return number


def seat(conn, me: Actor, project: int, roles: list[str]) -> None:
    """Une session fait entrer d'autres rôles de sa personne dans un projet où elle est déjà. Quelqu'un d'autre y est, ou l'a créé : sa
    personne seule le décide, car le rôle lirait toute la liste, et l'autre verrait son nom."""
    row = entered(conn, me, project)
    # Ligne tenue : personne n'y entre entre ce contrôle et l'écriture.
    conn.execute("SELECT 1 FROM projects WHERE id = %s FOR UPDATE", (project,))
    if row["author"] != me.account or conn.execute("SELECT 1 FROM members WHERE project_id = %s AND account_id <> %s", (project, me.account)).fetchone():
        raise HTTPException(403, "une autre personne est dans ce projet : ta personne seule y fait entrer un rôle, sur sa page Projets")
    for role in sorted({key(one) for one in roles}):
        conn.execute("INSERT INTO seats (project_id, account_id, role_key) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (project, me.account, role))


def listed(conn, me: Actor) -> list[dict]:
    """Ses projets ouverts ; pour une session, ceux où sa personne l'a fait entrer."""
    return conn.execute("""SELECT p.* FROM projects p JOIN members m ON m.project_id = p.id
                           WHERE m.account_id = %(me)s AND p.closed_at IS NULL AND (%(role)s::text IS NULL OR EXISTS (
                               SELECT 1 FROM seats s WHERE s.project_id = p.id AND s.account_id = %(me)s AND s.role_key = %(role)s))
                           ORDER BY p.name, p.id""", {"me": me.account, "role": me.role and key(me.role)}).fetchall()


def entered(conn, me: Actor, project: int) -> dict:
    """Le projet, si `me` en est ; sinon le même refus, qu'il existe ou non."""
    row = next((one for one in listed(conn, me) if one["id"] == project), None)
    if row is None:
        raise HTTPException(404, "aucun projet ouvert à ce numéro pour toi")
    return row


def led(conn, me: int, project: int) -> dict:
    row = entered(conn, Actor(me), project)
    if row["author"] != me:
        raise HTTPException(403, "seule la personne qui a créé le projet peut faire cela")
    return row


def close_project(conn, me: int, project: int) -> None:
    led(conn, me, project)
    conn.execute("UPDATE projects SET closed_at = now() WHERE id = %s", (project,))


def people(conn, project: int) -> list[dict]:
    """Ses membres : leur nom, et les rôles qu'ils y font entrer."""
    return conn.execute("""SELECT a.id, a.name, array_remove(array_agg(s.role_key ORDER BY s.role_key), NULL) AS roles
                           FROM members m JOIN accounts a ON a.id = m.account_id
                           LEFT JOIN seats s ON s.project_id = m.project_id AND s.account_id = m.account_id
                           WHERE m.project_id = %s AND a.closed_at IS NULL GROUP BY a.id, a.name ORDER BY a.name, a.id""", (project,)).fetchall()


def add_person(conn, me: int, project: int, other: int) -> None:
    led(conn, me, project)
    conn.execute("SELECT 1 FROM projects WHERE id = %s FOR UPDATE", (project,))
    link = links.between(conn, me, other)
    if link is None or link["accepted_at"] is None:
        raise HTTPException(403, "aucun lien accepté avec cette personne : invite-la d'abord")
    if len(people(conn, project)) >= PEOPLE_MAX:
        raise HTTPException(429, f"{PEOPLE_MAX} personnes au plus dans un projet")
    conn.execute("INSERT INTO members (project_id, account_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (project, other))


def remove_person(conn, me: int, project: int, other: int) -> None:
    """La retirer, ou en sortir soi-même. Ses tâches ouvertes reviennent à la personne qui a créé le projet."""
    row = entered(conn, Actor(me), project) if other == me else led(conn, me, project)
    if other == row["author"]:
        raise HTTPException(409, "la personne qui a créé le projet n'en sort pas : elle le ferme")
    conn.execute("""UPDATE project_tasks SET carrier = %s, carrier_role = NULL, handed_at = NULL, status = 'a_faire', waits_for = NULL
                    WHERE project_id = %s AND carrier = %s AND closed_at IS NULL""", (row["author"], project, other))
    conn.execute("DELETE FROM seats WHERE project_id = %s AND account_id = %s", (project, other))
    conn.execute("DELETE FROM members WHERE project_id = %s AND account_id = %s", (project, other))


def parted(conn, one: int, other: int) -> None:
    """Leur lien est coupé : chacun sort des projets de l'autre."""
    for author, guest in ((one, other), (other, one)):
        for row in conn.execute("""SELECT p.id FROM projects p JOIN members m ON m.project_id = p.id
                                   WHERE p.author = %s AND m.account_id = %s AND p.closed_at IS NULL""", (author, guest)).fetchall():
            remove_person(conn, author, row["id"], guest)


def seat_roles(conn, me: int, project: int, roles: list[str]) -> None:
    """Les rôles de `me` dans ce projet : cette liste, et elle seule. Les tâches d'un rôle retiré reviennent à `me`."""
    entered(conn, Actor(me), project)
    wanted = sorted({key(role) for role in roles})
    conn.execute("DELETE FROM seats WHERE project_id = %s AND account_id = %s", (project, me))
    for role in wanted:
        conn.execute("INSERT INTO seats (project_id, account_id, role_key) VALUES (%s, %s, %s)", (project, me, role))
    conn.execute("""UPDATE project_tasks SET carrier_role = NULL, handed_at = NULL
                    WHERE project_id = %s AND carrier = %s AND carrier_role IS NOT NULL AND NOT carrier_role = ANY(%s) AND closed_at IS NULL""", (project, me, wanted))


# ---------- Les tâches ----------

def tasks(conn, me: Actor, project: int) -> list[dict]:
    """Les ouvertes, puis les dernières closes. Une session ne lit jamais, même close, ce que sa personne ne lui a pas confié."""
    entered(conn, me, project)
    rows = conn.execute("""(SELECT * FROM project_tasks WHERE project_id = %(p)s AND closed_at IS NULL)
                           UNION ALL (SELECT * FROM project_tasks WHERE project_id = %(p)s AND closed_at IS NOT NULL ORDER BY closed_at DESC LIMIT %(n)s)
                           ORDER BY closed_at DESC NULLS FIRST, due NULLS LAST, id""", {"p": project, "n": CLOSED_SHOWN}).fetchall()
    return [row for row in rows if me.role is None or not never_handed(row)]


def never_handed(row: dict) -> bool:
    return row["carrier_role"] is not None and row["handed_at"] is None


def waits_for_hand(row: dict) -> bool:
    return never_handed(row) and row["closed_at"] is None


def signed(role: str | None, account: int, names: dict[int, str]) -> str:
    """Un nom de rôle ne va jamais seul : deux personnes peuvent avoir le même."""
    person = names.get(account, "une personne partie")
    return f"{role} (session de {person})" if role else person


def check_carrier(conn, project: int, who: Actor) -> None:
    found = next((one for one in people(conn, project) if one["id"] == who.account), None)
    if found is None or (who.role is not None and key(who.role) not in found["roles"]):
        raise Refused("cette personne ou ce rôle n'est pas dans le projet")


def add(conn, me: Actor, project: int, new: New) -> dict:
    entered(conn, me, project)
    check_carrier(conn, project, new.carrier)
    if not is_line(new.title, TITLE_MAX):
        raise Refused(f"le titre tient en une ligne de {TITLE_MAX} caractères : mets la suite dans le détail")
    if new.text is not None:
        check_text(new.text, "détail")
    count = conn.execute("""SELECT count(*) FILTER (WHERE closed_at IS NULL) AS open,
                                   count(*) FILTER (WHERE author = %(me)s AND author_role IS NOT NULL AND created_at > now() - interval '1 day') AS today,
                                   count(*) FILTER (WHERE author = %(me)s AND author_role IS NOT NULL AND carrier = %(to)s AND closed_at IS NULL) AS waiting
                            FROM project_tasks WHERE project_id = %(p)s""", {"me": me.account, "to": new.carrier.account, "p": project}).fetchone()
    if count["open"] >= OPEN_MAX:
        raise HTTPException(429, f"{OPEN_MAX} tâches ouvertes au plus dans un projet : clos-en d'abord")
    if me.role and (count["today"] >= SESSION_DAY_MAX or new.carrier.account != me.account and count["waiting"] >= SESSION_WAITING_MAX):
        raise HTTPException(429, f"tes sessions ont déjà {SESSION_WAITING_MAX} tâches ouvertes chez cette personne, ou en ont écrit {SESSION_DAY_MAX} en un jour")
    # Une session écrit dans l'espace de la sienne dans le même geste (tools/project.py) ; une page le fait ensuite (handed).
    is_handed = me.role is not None and new.carrier.role is not None and new.carrier.account == me.account
    return conn.execute("""INSERT INTO project_tasks (project_id, title, text, author, author_role, carrier, carrier_role, due, handed_at)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s THEN now() END) RETURNING *""",
                        (project, new.title, new.text, me.account, me.role, new.carrier.account, new.carrier.role and key(new.carrier.role), new.due, is_handed)).fetchone()


def task(conn, me: Actor, number: int) -> dict:
    """Une tâche ouverte d'un de ses projets."""
    row = conn.execute("SELECT * FROM project_tasks WHERE id = %s FOR UPDATE", (number,)).fetchone()
    if row is None or row["project_id"] not in {one["id"] for one in listed(conn, me)} or me.role and waits_for_hand(row):
        raise HTTPException(404, "aucune tâche à ce numéro pour toi")
    if row["closed_at"] is not None:
        raise HTTPException(409, "cette tâche est déjà close")
    return row


def carries(me: Actor, row: dict) -> bool:
    """Une personne agit aussi pour ses sessions ; une session, pour elle seule."""
    return row["carrier"] == me.account and (me.role is None or row["carrier_role"] == key(me.role))


def wrote(me: Actor, row: dict) -> bool:
    return row["author"] == me.account and (me.role is None or key(row["author_role"] or "") == key(me.role))


def move(conn, me: Actor, number: int, status: str, said: str | None = None) -> dict:
    """Changer son état. `said` : ce qu'elle attend (en_attente), ou le résultat (faite, refusee)."""
    row = task(conn, me, number)
    if status not in OPEN + CLOSED:
        raise Refused("état inconnu")
    if not (wrote(me, row) if status == "retiree" else carries(me, row)):
        raise HTTPException(403, "seul qui l'a écrite la retire" if status == "retiree" else "seul qui porte cette tâche en change l'état")
    if status == "en_attente" and not (said and is_line(said, LINE_MAX)):
        raise Refused(f"dis ce qu'elle attend, en une ligne de {LINE_MAX} caractères")
    if status in CLOSED and said is not None:
        check_text(said, "résultat")
    return conn.execute("""UPDATE project_tasks SET status = %(status)s, waits_for = CASE WHEN %(status)s = 'en_attente' THEN %(said)s END,
                                  result = CASE WHEN %(closed)s THEN %(said)s END, closed_at = CASE WHEN %(closed)s THEN now() END
                           WHERE id = %(id)s RETURNING *""", {"status": status, "said": said, "closed": status in CLOSED, "id": number}).fetchone()


def to_hand(conn, me: int, number: int) -> dict:
    """La tâche destinée à une session de `me`, que `me` va lui confier."""
    row = task(conn, Actor(me), number)
    if row["carrier"] != me or not waits_for_hand(row):
        raise HTTPException(404, "aucune tâche à confier à ce numéro")
    return row


def handed(conn, me: int, number: int) -> None:
    """Elle est écrite dans l'espace de `me`."""
    conn.execute("UPDATE project_tasks SET handed_at = coalesce(handed_at, now()) WHERE id = %s AND carrier = %s AND carrier_role IS NOT NULL AND closed_at IS NULL", (number, me))


def answered(conn, me: int, number: int) -> dict:
    """Une tâche qu'une session de `me` avait écrite pour quelqu'un d'autre, et qui est faite ou refusée : `me` peut le lui dire."""
    row = conn.execute("SELECT * FROM project_tasks WHERE id = %s", (number,)).fetchone()
    if row is None or not is_answered(row, me) or row["project_id"] not in {one["id"] for one in listed(conn, Actor(me))}:
        raise HTTPException(404, "aucune réponse à rendre à ce numéro")
    return row


def is_answered(row: dict, me: int) -> bool:
    return row["author"] == me and row["author_role"] is not None and row["carrier"] != me and row["status"] in ("faite", "refusee")
