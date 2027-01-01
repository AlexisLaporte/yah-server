"""La recherche de l'application : les tâches, les agents, les groupes et les textes où se trouvent les mots cherchés, en un appel."""
from typing import Literal

from . import history, tasks
from .documents import LIVE
from .history import excerpt, has_all
from .rules import TRANSVERSE
from .site import Shown

TASKS, TEXTS = 20, 30


class FoundAgent(Shown):
    name: str
    longName: str | None
    group: str
    isActive: bool


class FoundText(Shown):
    group: str
    kind: Literal["brief", "chantier", "role"]
    name: str
    # Autour du premier mot trouvé ; None s'il n'est que dans le nom.
    excerpt: str | None


class Found(Shown):
    open: list[tasks.TaskSummary]
    # Il y en a d'autres : la liste des tâches les montre toutes.
    hasMoreOpen: bool
    closed: list[tasks.TaskSummary]
    hasMoreClosed: bool
    agents: list[FoundAgent]
    groups: list[str]
    texts: list[FoundText]


NOTHING = Found(open=[], hasMoreOpen=False, closed=[], hasMoreClosed=False, agents=[], groups=[], texts=[])


def everywhere(conn, q: str) -> Found:
    words = history.words_of(q)
    if not words:
        return NOTHING
    opened = history.still_open(conn, q, TASKS + 1)
    closed, following = history.page(conn, history.Wanted(q=q, is_task=True), TASKS)
    roles = conn.execute("SELECT name, long_name, group_name, status FROM actors WHERE kind = 'role' ORDER BY status, name").fetchall()
    groups = conn.execute("SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()
    texts = conn.execute(f"{LIVE} WHERE NOT deleted ORDER BY group_name = '_', group_name, kind, name_key").fetchall()
    return Found(
        open=tasks.summaries(conn, opened[:TASKS]), hasMoreOpen=len(opened) > TASKS, closed=tasks.summaries(conn, closed), hasMoreClosed=following is not None,
        agents=[FoundAgent(name=row["name"], longName=row["long_name"], group=row["group_name"] or TRANSVERSE, isActive=row["status"] == "active")
                for row in roles if has_all(words, row["name"], row["long_name"])],
        groups=[row["name"] for row in groups if has_all(words, row["name"])],
        texts=[FoundText(group=row["group_name"], kind=row["kind"], name=row["name"], excerpt=excerpt(row["body"], words))
               for row in texts if has_all(words, row["group_name"], row["name"], row["body"])][:TEXTS])
