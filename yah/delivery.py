"""La pause de la remise : posée, aucun fil ne devient un tour d'une session, aucune notification ne part ;
les demandes attendent dans la boîte. Seule la personne la pose et la lève, par /boite ou par `yah pause`
sur le serveur ; une session jamais.
"""
from .rules import ms


def load(conn) -> dict:
    return conn.execute("SELECT * FROM delivery").fetchone()


def public(row: dict) -> dict:
    return {"version": row["version"],
            "paused": None if row["paused_at"] is None else {"since": ms(row["paused_at"]), "by": row["paused_by"]}}


def set_pause(conn, paused: bool, by: str) -> None:
    conn.execute(
        """UPDATE delivery SET paused_at = CASE WHEN %(on)s THEN coalesce(paused_at, now()) END,
                               paused_by = CASE WHEN %(on)s THEN coalesce(paused_by, %(by)s) END""",
        {"on": paused, "by": by})
