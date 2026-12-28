"""Les départs : une session qui quitte un rôle pour un autre, ou pour aucun. yah le constate en comparant deux listes de la
même machine. Le rôle quitté ne doit pas se rouvrir sur une conversation plus ancienne : le mod lit ici de quand date le départ.
"""
from . import reservations
from .names import Names
from .rules import ms


def note(conn, machine: str, before: list[dict], after: list[dict]) -> None:
    """Garde, pour chaque rôle que yah connaît, son dernier départ. Un renommage n'en est pas un : l'identifiant reste.
    Celui d'un rôle réservé à une autre machine est ignoré, comme la session qui s'en dit."""
    known, reserved = Names(conn), reservations.reserved_roles(conn)

    def role_of(one: dict) -> str | None:
        return known.key(one["role"]) if one.get("role") else None
    now = {one["sid"]: role_of(one) for one in after}
    for one in before:
        left = role_of(one)
        if reservations.impostor(one, machine, reserved):
            continue
        if left is not None and one["sid"] in now and now[one["sid"]] != left:
            conn.execute(
                """INSERT INTO role_departures (role_key, machine, sid)
                   SELECT name_key, %s, %s FROM actors WHERE name_key = %s AND kind = 'role'
                   ON CONFLICT (role_key) DO UPDATE SET machine = excluded.machine, sid = excluded.sid, at = now()""",
                (machine, one["sid"], left))


def listed(conn) -> list[dict]:
    """Le dernier départ de chaque rôle actif, sous son nom actuel."""
    return [{"role": row["name"], "at": ms(row["at"]), "machine": row["machine"], "sid": row["sid"]} for row in conn.execute(
        """SELECT a.name, d.at, d.machine, d.sid FROM role_departures d JOIN actors a ON a.name_key = d.role_key
           WHERE a.status = 'active' ORDER BY a.name_key""").fetchall()]
