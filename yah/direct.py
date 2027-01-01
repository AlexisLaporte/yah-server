"""L'écran et la conversation d'une session en direct : le programme de sa machine les envoie tant que la personne les regarde.

Rien n'est gardé : seul le dernier état vit en mémoire, et s'efface quand plus personne ne le regarde. La machine
retire les secrets avant l'envoi. D'un écran, yah refuse ce qui n'est pas du texte coloré, et n'envoie à la page que les
lignes changées ; d'une conversation, il envoie les derniers échanges, masqués une fois encore. Rien ne va de la page vers
le terminal : la machine n'apprend de yah que les sessions regardées.
Tout se passe dans la boucle de l'application : aucun verrou."""
import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .mask import masked

COLOURS = re.compile(r"\x1b\[[0-9;:]*m")
CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Avant de montrer un état, l'accès est revérifié s'il ne l'a pas été depuis ce temps.
RECHECK_S = 3.0
# Sans rien à dire pendant BEAT_S, un signe garde la connexion ouverte, et l'on revérifie qui regarde.
BEAT_S, LIFE_S = 20.0, 600.0


class Screen(BaseModel):
    """L'écran entier. `cursor` : colonne et ligne, depuis 0 ; absent s'il est caché."""
    model_config = ConfigDict(extra="forbid", strict=True)
    sid: str
    cols: int = Field(ge=1, le=1000)
    rows: int = Field(ge=1, le=500)
    cursor: Annotated[list[int], Field(min_length=2, max_length=2)] | None = None
    lines: list[Annotated[str, Field(max_length=32_000)]] = Field(max_length=500)

    @model_validator(mode="after")
    def is_plain(self) -> "Screen":
        if len(self.lines) > self.rows:
            raise ValueError("plus de lignes que l'écran")
        if self.cursor and not (0 <= self.cursor[0] <= self.cols and 0 <= self.cursor[1] < self.rows):
            raise ValueError("curseur hors de l'écran")
        if any(CONTROLS.search(COLOURS.sub("", line)) for line in self.lines):
            raise ValueError("une ligne ne porte que du texte et des couleurs")
        return self


class Refused(BaseModel):
    """Pourquoi la machine n'envoie pas : terminal qu'elle ne sait pas lire, réglage, session fermée, secrets
    impossibles à retirer, ou signe « écran regardé » impossible à montrer dans la session."""
    model_config = ConfigDict(extra="forbid", strict=True)
    sid: str
    refused: Literal["terminal", "setting", "closed", "mask", "sign"]


class Turn(BaseModel):
    """Un tour : ce que la personne a tapé, ce que la session lui a écrit, ou ce qu'elle a fait, en une ligne."""
    model_config = ConfigDict(extra="forbid")
    who: Literal["person", "session", "step"]
    text: str = Field(min_length=1, max_length=8_000)
    at: int | None = Field(default=None, ge=0)


class Talk(BaseModel):
    """Les derniers échanges d'une session."""
    model_config = ConfigDict(extra="forbid")
    sid: str
    turns: list[Turn] = Field(max_length=40)

    def cleaned(self) -> "Talk":
        return self.model_copy(update={"turns": [one.model_copy(update={"text": masked(one.text)}) for one in self.turns]})


class Unsaid(BaseModel):
    """Pourquoi la machine n'envoie pas la conversation."""
    model_config = ConfigDict(extra="forbid", strict=True)
    sid: str
    unsaid: Literal["setting", "closed", "sign"]


class Link:
    """La connexion du programme d'une machine : `changed` dit que la liste des sessions regardées a changé ; `has_talks`,
    qu'il envoie aussi les conversations."""
    def __init__(self, has_talks: bool = False) -> None:
        self.has_talks = has_talks
        self.changed = asyncio.Event()
        self.replaced = asyncio.Event()


Kind = Literal["screen", "talk"]
Watched = tuple[str, Kind, str]
State = Screen | Talk | str


class Viewer:
    """Une page ouverte, et ce qu'elle montre déjà."""
    def __init__(self) -> None:
        self.moved = asyncio.Event()
        self.shown: Screen | Talk | None = None
        self.said: str | None = None

    def next(self, state: State) -> str | None:
        """L'évènement qui mène de ce que la page montre à cet état ; None si elle le montre déjà."""
        if isinstance(state, str):
            if state == self.said:
                return None
            self.said, self.shown = state, None
            return event("absent", {"why": state})
        before = self.shown
        if state is before:
            return None
        self.said, self.shown = None, state
        if isinstance(state, Talk):
            return event("talk", {"turns": [one.model_dump() for one in state.turns]})
        is_whole = before is None or (before.cols, before.rows) != (state.cols, state.rows)
        old = [] if is_whole else before.lines
        most = max(len(old), len(state.lines))
        lines = {row: line for row in range(most)
                 if (line := at(state.lines, row)) != at(old, row) or (is_whole and row < len(state.lines))}
        return event("screen", {"whole": is_whole, "cols": state.cols, "rows": state.rows, "cursor": state.cursor, "lines": lines})


def at(lines: list[str], row: int) -> str:
    return lines[row] if row < len(lines) else ""


def event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class Direct:
    def __init__(self) -> None:
        self.links: dict[str, Link] = {}
        self.viewers: dict[Watched, set[Viewer]] = {}
        # Le dernier état de ce qui est regardé, ou pourquoi il n'y en a pas.
        self.states: dict[Watched, State] = {}

    # ---------- La machine ----------

    def join(self, machine: str, has_talks: bool = False) -> Link:
        """Une seule connexion par machine : la nouvelle remplace l'ancienne."""
        if old := self.links.get(machine):
            old.replaced.set()
        link = self.links[machine] = Link(has_talks)
        link.changed.set()
        self._forget(machine, link)
        return link

    def leave(self, machine: str, link: Link) -> None:
        if self.links.get(machine) is link:
            del self.links[machine]
            self._forget(machine, link)

    def watched(self, machine: str, kind: Kind = "screen") -> list[str]:
        return sorted(sid for name, which, sid in self.viewers if name == machine and which == kind)

    def take(self, machine: str, given: Screen | Refused | Talk | Unsaid) -> bool:
        """Faux si plus personne ne regarde : rien n'est pris."""
        key = (machine, "screen" if isinstance(given, Screen | Refused) else "talk", given.sid)
        if key not in self.viewers:
            return False
        self.states[key] = given.refused if isinstance(given, Refused) else given.unsaid if isinstance(given, Unsaid) else given
        self._wake(key)
        return True

    def _forget(self, machine: str, link: Link) -> None:
        """Ce que cette connexion envoyait. Sans elle, l'extension de la machine peut envoyer les conversations (routes/talks.py)."""
        for key in [one for one in self.viewers if one[0] == machine and (one[1] == "screen" or link.has_talks)]:
            self.states.pop(key, None)
            self._wake(key)

    def _wake(self, key: Watched) -> None:
        for viewer in self.viewers.get(key, ()):
            viewer.moved.set()

    def _say(self, machine: str) -> None:
        if link := self.links.get(machine):
            link.changed.set()

    # ---------- La page ----------

    def state(self, key: Watched) -> State:
        return self.states.get(key) or ("wait" if key[0] in self.links or key[1] == "talk" else "offline")

    async def watch(self, machine: str, sid: str, is_allowed: Callable[[], Awaitable[bool]], beat: float = BEAT_S,
                    life: float = LIFE_S, kind: Kind = "screen") -> AsyncIterator[str]:
        """Les évènements d'une page. Une page lente ne reçoit que le dernier état. Le flux finit après `life`, ou dès que
        `is_allowed` dit non : la page se reconnecte, et l'entrée revérifie qui est là."""
        key, viewer, clock = (machine, kind, sid), Viewer(), asyncio.get_running_loop().time
        self.viewers.setdefault(key, set()).add(viewer)
        self._say(machine)
        try:
            yield "retry: 2000\n\n"
            end = clock() + life
            checked = clock()
            while clock() < end:
                viewer.moved.clear()
                if clock() - checked >= min(beat, RECHECK_S):
                    checked = clock()
                    if not await is_allowed():
                        return
                if said := viewer.next(self.state(key)):
                    yield said
                try:
                    await asyncio.wait_for(viewer.moved.wait(), beat)
                except TimeoutError:
                    yield ": là\n\n"
        finally:
            left = self.viewers[key]
            left.discard(viewer)
            if not left:
                del self.viewers[key]
                self.states.pop(key, None)
                self._say(machine)
