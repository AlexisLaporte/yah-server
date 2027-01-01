"""Le départ d'une personne : leur lien coupé, elle sort d'un coup de tous les groupes de l'autre et des tâches qui lui étaient ouvertes seules.

La coupure, dans le commun, la laisse déjà dehors ; reste à rendre ce qu'elle portait et à ne plus la compter parmi qui lit, dans l'espace de chacun. Ce second temps, s'il
échoue, se refait tout seul : l'horloge des entrées (entry_page.Sweep) relit chaque espace. Elle n'agit que sur la preuve d'un lien coupé ou d'un compte fermé, jamais parce
qu'un lien ne se trouve pas."""
import logging

from . import alone, humans
from .commons import links, shared
from .forms import Inside
from .locks import CHART, lock
from .moves import Speaker
from .rules import PERSON

log = logging.getLogger("yah.leaving")
ENTERED = """SELECT account, link, actor_key, group_name, NULL::bigint AS thread_id FROM humans WHERE left_at IS NULL
             UNION ALL SELECT account, link, actor_key, group_name, NULL FROM observers WHERE left_at IS NULL
             UNION ALL SELECT account, link, actor_key, NULL, thread_id FROM task_guests WHERE left_at IS NULL"""


def depart(conn, owner: int, account: int, ended: dict[int, int]) -> None:
    """Dans l'espace d'`owner`, ce que ce compte tenait de ces liens. Qui a coupé signe : la personne de l'espace, ou celle qui part."""
    lock(conn, CHART)
    left = set()
    for row in conn.execute(f"SELECT * FROM ({ENTERED}) entered WHERE account = %s AND link = ANY(%s) ORDER BY group_name, thread_id", (account, list(ended))).fetchall():
        who = Speaker(PERSON, "page", None, f"compte {owner}") if ended[row["link"]] == owner else Speaker(row["actor_key"], "membre", None, f"compte {account}")
        if row["thread_id"] is None:
            # Inscrite deux fois au même groupe, une fois à chaque place : le premier retrait ferme les deux.
            if row["group_name"] not in left:
                humans.remove(conn, account, row["group_name"], who)
            left.add(row["group_name"])
        else:
            alone.close_to(conn, who, account, row["thread_id"])


def cut(conn, me: int, link: int) -> int:
    """Dans le commun : leur lien, et les projets de l'un où l'autre était. Rend l'autre personne ; `clear` ensuite, une fois ceci écrit."""
    other = links.cut(conn, me, link)
    shared.parted(conn, me, other)
    return other


def clear(inside: Inside, me: int, other: int, link: int) -> None:
    for owner, guest in ((me, other), (other, me)):
        if inside.of(owner) is None:
            continue
        try:
            with inside.opened(owner, writes=True) as conn:
                depart(conn, owner, guest, {link: me})
        except Exception as error:
            log.error("départ remis à l'horloge : %s", type(error).__name__)


def sweep(pool, inside: Inside) -> None:
    for owner in inside.owners():
        try:
            tidy(pool, inside, owner)
        except Exception as error:
            log.error("départs pas relus dans un espace : %s", type(error).__name__)


def tidy(pool, inside: Inside, owner: int) -> None:
    with inside.opened(owner) as conn:
        held = {row["account"]: row["links"] for row in conn.execute(f"SELECT account, array_agg(DISTINCT link) AS links FROM ({ENTERED}) entered GROUP BY account").fetchall()}
    if not held:
        return
    with pool.connection() as conn:
        gone = {account: found for account, ids in held.items() if (found := links.ended(conn, account, ids))}
    for account, found in gone.items():
        with inside.opened(owner, writes=True) as conn:
            depart(conn, owner, account, found)
