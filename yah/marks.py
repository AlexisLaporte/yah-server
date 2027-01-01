"""Les repères de changement, gardés en mémoire pour répondre 304 sans toucher à la base.

Chaque écriture prend un numéro dans la séquence yah_seq. Un repère est le plus grand
numéro d'une famille (textes, rôles, sessions, ouvertures, fils). Le processus le relève
lui-même à chaque écriture ; il le relit en base au plus toutes les REFRESH_S secondes,
pour voir aussi ce qu'un autre processus aurait écrit.
"""
import threading
import time

REFRESH_S = 5.0

QUERIES = {
    "documents": "SELECT coalesce(max(seq), 0) AS mark FROM documents",
    "actors": "SELECT coalesce(max(seq), 0) AS mark FROM actors",
    "projects": "SELECT coalesce(max(seq), 0) AS mark FROM projects",
    "sessions": "SELECT coalesce(max(seq), 0) AS mark FROM session_snapshots",
    "openings": "SELECT coalesce(max(seq), 0) AS mark FROM openings",
    "threads": "SELECT coalesce(max(seq), 0) AS mark FROM threads",
}


class Marks:
    def __init__(self, pool):
        self.pool = pool
        self.lock = threading.Lock()
        self.values: dict[str, tuple[int, float]] = {}

    def get(self, name: str) -> int:
        now = time.monotonic()
        with self.lock:
            known = self.values.get(name)
            if known and now - known[1] < REFRESH_S:
                return known[0]
        return self.read(name, now)

    def read(self, name: str, now: float) -> int:
        with self.pool.connection() as conn:
            mark = conn.execute(QUERIES[name]).fetchone()["mark"]
        with self.lock:
            old = self.values.get(name, (0, 0.0))[0]
            self.values[name] = (max(mark, old), now)
            return self.values[name][0]

    def advance(self, *names: str) -> None:
        """Relit ces repères en base, après une écriture qui touche plusieurs familles à la fois."""
        for name in names:
            self.read(name, time.monotonic())

    def bump(self, name: str, seq: int) -> None:
        with self.lock:
            old, at = self.values.get(name, (0, 0.0))
            self.values[name] = (max(old, seq), at)
