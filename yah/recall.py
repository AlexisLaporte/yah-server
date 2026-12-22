"""Ce que le temps change, sans qu'aucun acteur n'agisse : le jour venu, une demande revient en tête de
« maintenant » (agenda.py), et une échéance atteinte change l'urgence.

Un fil d'exécution passe toutes les PERIOD_S secondes. Un passage manqué se rattrape au suivant : la condition
est « ce jour est atteint », pas « c'est l'heure ».
"""
import logging
import threading
from datetime import date

from . import agenda
from .gestures import Speaker, begin, place, say, touch

PERIOD_S = 60
YAH = Speaker(None, "rappel", None, None)
BACK = f"""status = 'ouverte' AND coalesce(reminders[1], CASE WHEN queue = 'later' THEN due - {agenda.NOTICE_DAYS} END) <= %s"""

log = logging.getLogger("yah.recall")


def bring_back(conn) -> int:
    """Ramène les demandes dont le jour est atteint, une annonce chacune même si plusieurs rappels sont passés.
    La plus pressante finit en tête. Celle qui attend une personne extérieure n'a pas de file : elle arrive en nouvelle."""
    day = agenda.reached()
    rows = conn.execute(f"SELECT * FROM threads WHERE {BACK} ORDER BY rank DESC NULLS FIRST, id DESC", (day,)).fetchall()
    for row in sorted(rows, key=agenda.weight, reverse=True):
        detail: dict[str, object] = {"reminder": agenda.returns_on(row).isoformat()}
        sets: dict[str, object] = {"reminders": [one for one in row["reminders"] if one > day]}
        if row["owner"] is None:
            detail["queue"] = "now"
            sets |= {"queue": "now", "rank": place(conn, row["assignee_key"], "now", row["id"], None, False, row["starred"])}
        say(conn, row["id"], YAH, "rangee", why(row), detail=detail)
        touch(conn, row["id"], ", ".join(f"{name} = %s" for name in sets), tuple(sets.values()), True)
    return len(rows)


def why(row: dict) -> str:
    """Ce que lit son porteur, quelle que soit la version de son poste."""
    cause = f"Rappel du {row['reminders'][0]:%d/%m}" if row["reminders"] else f"À rendre le {row['due']:%d/%m}"
    return f"{cause} : " + ("la demande revient en tête de « maintenant »." if row["owner"] is None else f"« {row['owner']} » devait avancer, c'est le jour d'y revenir.")


def turn_day(conn, day: date) -> int:
    """Les demandes à rendre ce jour changent d'urgence sans changer d'état : un nouveau repère suffit
    pour que chaque poste les relise."""
    return conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE status = 'ouverte' AND due = %s", (day,)).rowcount


class Clock(threading.Thread):
    def __init__(self, pool, marks):
        super().__init__(name="yah-recall", daemon=True)
        self.pool, self.marks = pool, marks
        self.stopped = threading.Event()
        self.day: date | None = None

    def run(self) -> None:
        while not self.stopped.wait(PERIOD_S):
            try:
                self.tick()
            except Exception:
                # Dit au journal, repris au passage suivant : le service, lui, continue de répondre.
                log.exception("rappels : passage raté")

    def tick(self) -> int:
        """Un passage ; rend le nombre de demandes ramenées ou relues."""
        day = agenda.today()
        with self.pool.connection() as conn:
            is_late = conn.execute(f"SELECT EXISTS (SELECT 1 FROM threads WHERE {BACK}) AS found", (agenda.reached(),)).fetchone()["found"]
            if day == self.day and not is_late:
                return 0
            with conn.transaction():
                begin(conn)
                changed = bring_back(conn) + (turn_day(conn, day) if day != self.day else 0)
        self.day = day
        self.marks.advance("threads")
        return changed

    def stop(self) -> None:
        self.stopped.set()
        self.join()
