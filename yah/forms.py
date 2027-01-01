"""Les pages que l'aiguillage (host.py) sert à une personne connectée : lire un formulaire, et écrire dans son espace en son nom."""
import datetime
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict

from . import actors, gestures
from .commons import links
from .routes.edit import HEADERS, same_origin
from .rules import PERSON, Refused
from .space import enter
from .tools.words import plain
from .ui import note


# Une écriture de l'application vient d'une page de yah.
WRITES = {"dependencies": [Depends(same_origin)]}


class Given(BaseModel):
    """Ce qu'envoie l'application ; un champ inconnu est refusé."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def for_app(seated: Callable) -> Callable:
    """La personne connectée, pour l'application : une connexion expirée se dit (401) au lieu de mener à la page d'entrée."""
    def known(request: Request):
        try:
            return seated(request)
        except HTTPException as error:
            raise HTTPException(401, "connexion expirée") if error.status_code == 303 else error from None
    return known


def said_by(error: Exception) -> str:
    text = str(getattr(error, "detail", error))
    return note("bad", f"{text[:1].upper()}{text[1:]}.")


def back_to(home: str, **query: object) -> RedirectResponse:
    return RedirectResponse(f"{home}?{urllib.parse.urlencode(query)}", status_code=303, headers=HEADERS)


async def act(request: Request, commons_pool: Callable, seated: Callable, home: str, work: Callable, refused: Callable, fresh: bool = False):
    """Un geste dans le commun, puis sa réponse : `work(conn, me, fields)` rend ce qui la fabrique, une fois le geste écrit. `refused(me, note, status,
    fields)` : la page, avec la raison. `fresh` : il faut avoir prouvé qui l'on est il y a peu."""
    same_origin(request.headers.get("origin"))
    try:
        fields = urllib.parse.parse_qs((await request.body()).decode(errors="replace"), max_num_fields=300)
    except ValueError:
        raise HTTPException(422, "formulaire illisible") from None

    def run():
        me = seated(request, home)
        if fresh and not me.is_fresh:
            return RedirectResponse(f"/entrer?vers={home}", status_code=303, headers=HEADERS)
        try:
            with commons_pool().connection() as conn, conn.transaction():
                links.begin(conn)
                done = work(conn, me, fields)
        except (HTTPException, Refused) as error:
            return refused(me, said_by(error), getattr(error, "status_code", 422), fields)
        return done(me)
    return await run_in_threadpool(run)


# ---------- Les champs ----------

def first(fields: dict[str, list[str]], name: str) -> str:
    """Sans caractère invisible : ce que la personne relit est tout ce que lira une session."""
    return plain(fields.get(name, [""])[0]).strip()


def text_of(fields: dict[str, list[str]], name: str) -> str | None:
    return first(fields, name) or None


def number(fields: dict[str, list[str]], name: str) -> int:
    given = first(fields, name)
    if not given.isascii() or not given.isdigit() or len(given) > 18:
        raise HTTPException(422, "numéro attendu")
    return int(given)


def day(fields: dict[str, list[str]]) -> datetime.date | None:
    given = first(fields, "due")
    try:
        return datetime.date.fromisoformat(given) if given else None
    except ValueError:
        raise HTTPException(422, "la date s'écrit AAAA-MM-JJ") from None


def cited(*parts: str | None) -> str:
    return "\n".join(f"> {line}" for line in plain("\n\n".join(filter(None, parts))).splitlines())


# ---------- Son espace ----------

@contextmanager
def reading(found) -> Iterator:
    """La base de cette organisation, dans une transaction."""
    enter(found.space)
    with found.app.state.pool.connection() as conn, conn.transaction():
        yield conn


class Inside:
    """L'espace d'une personne, vu d'une page du commun : sa première organisation, la seule où d'autres entrent. Les autres n'ont qu'elle (`further`)."""

    def __init__(self, spaces: dict):
        self.spaces = spaces

    def of(self, account: int):
        return next((one for one in self.spaces.values() if one.account == account and one.is_home), None)

    def owners(self) -> list[int]:
        return sorted(one.account for one in list(self.spaces.values()) if one.is_home)

    def every(self, account: int) -> list:
        return [one for one in list(self.spaces.values()) if one.account == account]

    def further(self, account: int) -> list:
        """Ses autres organisations."""
        return [one for one in self.every(account) if not one.is_home]

    @contextmanager
    def opened(self, account: int, writes: bool = False) -> Iterator:
        """La base de son espace, dans une transaction ; ce qui y est écrit se voit aussitôt chez ses machines."""
        found = self.of(account)
        if found is None:
            raise HTTPException(409, "ce compte n'a pas encore d'espace")
        with reading(found) as conn:
            yield conn
        if writes:
            for family in ("threads", "actors"):
                found.app.state.marks.advance(family)

    def notify(self, account: int, one: dict) -> None:
        """Une demande arrivée chez cette personne part sur ses appareils."""
        app = self.of(account).app
        app.state.push.notify(app.state.pool, one)

    def roles(self, account: int) -> list[str]:
        """Ses rôles qu'une autre personne peut connaître : aucun rôle privé."""
        found = self.of(account)
        if found is None:
            return []
        enter(found.space)
        with found.app.state.pool.connection() as conn:
            return [row["name"] for row in conn.execute("SELECT name FROM actors WHERE kind = 'role' AND status = 'active' AND NOT is_private ORDER BY name_key").fetchall()]

    def write(self, account: int, about: str, subject: str, text: str, role: str, due: datetime.date | None = None) -> str:
        """Dans son espace, une demande à ce rôle, signée d'elle ; le texte d'une autre personne y est cité. `about` dit si un geste coupé au milieu
        l'avait déjà écrite. Rend le rôle qui l'a."""
        found = self.of(account)
        if found is None:
            raise HTTPException(409, "ce compte n'a pas encore d'espace")
        enter(found.space)
        with found.app.state.pool.connection() as conn, conn.transaction():
            gestures.begin(conn)
            there = conn.execute("SELECT assignee_key FROM threads WHERE author_key = %s AND about = %s", (PERSON, about)).fetchone()
            if there is None:
                wish = gestures.Opening("demande", subject, text, actor=actors.role_of(conn, role)["name"], due=due, about=about)
                gestures.open_thread(conn, gestures.Speaker(PERSON, "page", None, f"compte {account}"), wish)
        found.app.state.marks.advance("threads")
        return there["assignee_key"] if there else role
