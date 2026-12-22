"""Les relèves par pages : `limit` éléments au plus (100 par défaut, 500 au plus) et au plus
2 Mio de corps ; une page n'est jamais vide s'il reste quelque chose (un élément fait au plus
256 Kio). `more: true` quand il en reste."""
from collections.abc import Callable

from fastapi import Query

DEFAULT_LIMIT = 100
MAX_LIMIT = 500
MAX_PAGE_BYTES = 2 * 1024 * 1024

Limit = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)


def cut(rows: list[dict], limit: int, size_of: Callable[[dict], int]) -> tuple[list[dict], bool]:
    """`rows` lus avec LIMIT limit + 1 : la page, et s'il en reste."""
    kept, total = [], 0
    for row in rows[:limit]:
        total += size_of(row)
        if kept and total > MAX_PAGE_BYTES:
            return kept, True
        kept.append(row)
    return kept, len(rows) > limit
