"""La liste des sessions de chaque machine, publiée par son mod, lue par les autres.

Chaque publication remplace la liste entière de la machine. Une session est ouverte si
closedAt est vide et que sa machine a publié depuis moins de STALE_MS : une machine
éteinte ne retient pas le courrier de ses rôles.
"""
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..auth import machine_of
from .. import departures
from ..names import Names
from ..rules import GROUP, MACHINE, MAX_SESSIONS, SID, is_line, is_short, ms

router = APIRouter()
STALE_MS = 5 * 60 * 1000
SKEW_MS = 5 * 60 * 1000
UNKNOWN_RENDER = "?"


class Tmux(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["tmux"]
    session: str

    @field_validator("session")
    @classmethod
    def _session(cls, value: str) -> str:
        if not is_line(value, 120):
            raise ValueError("session tmux : 1 à 120 caractères, sans caractère de contrôle")
        return value


class Kitty(BaseModel):
    """Un identifiant de fenêtre n'est unique que dans son instance de kitty : listen la désigne
    (KITTY_LISTEN_ON, « unix:… » ou « tcp:… »)."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["kitty"]
    listen: str
    window: int = Field(ge=1)

    @field_validator("listen")
    @classmethod
    def _listen(cls, value: str) -> str:
        scheme, _, rest = value.partition(":")
        if scheme not in ("unix", "tcp") or not 1 <= len(rest) <= 250 or not rest.isprintable():
            raise ValueError("listen : « unix:… » ou « tcp:… », 1 à 250 caractères imprimables après le préfixe")
        return value


# La conversation dans Claude (claude.ai), pour la suivre et y répondre de n'importe où.
CLAUDE_LINK = r"^https://claude\.ai/code/session_[A-Za-z0-9]{1,64}$"
MOD_VERSION = r"^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$"


class Awaits(BaseModel):
    """Ce qu'elle attend, son tour fini : un travail de fond qui tourne (work), ou un réveil prévu (wakeup) à `until`. Jamais la commande ni un texte."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["work", "wakeup"]
    since: int = Field(ge=0)
    until: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _until(self) -> "Awaits":
        if self.kind == "wakeup" and self.until is None:
            raise ValueError("awaits : un réveil a son heure (until)")
        return self


class Session(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sid: str
    role: str | None = None
    name: str | None = None
    group: str | None = None
    state: Literal["working", "waiting", "idle"]
    waiting: Literal["question", "reply"] | None = None
    closedAt: int | None = None
    at: int
    typedAt: int | None = None
    # Les machines de rendu qui l'affichent : le YAH_RENDU de chaque client tmux attaché, « ? » pour un
    # client qui ne le dit pas ; hors tmux, sa propre machine. Liste vide : affichée nulle part.
    renders: list[str] | None = Field(default=None, max_length=8)
    # Pour rejoindre la session ouverte sur sa machine, et la reprendre fermée (claude --resume
    # <sid> dans cwd). Absents : inconnus.
    terminal: Tmux | Kitty | None = Field(default=None, discriminator="kind")
    link: str | None = Field(default=None, pattern=CLAUDE_LINK)
    cwd: str | None = None
    # Faux : fermée, et sa conversation n'est plus sur le disque de sa machine. Absent : elle se reprend.
    resumable: bool | None = None
    # La version du mod que la session a chargée : plus ancienne que celle du disque (Snapshot.mod)
    # tant qu'elle n'a pas rechargé. Absente : inconnue.
    mod: str | None = Field(default=None, pattern=MOD_VERSION)
    # Depuis quand la session est dans son état (ms) : en attente, l'heure de sa question ou de la
    # fin du tour attendu ; sinon le début du dernier tour (working) ou sa fin (idle). Absent : inconnu.
    stateAt: int | None = Field(default=None, ge=0)
    # Remis à null quand un tour commence ; relu à chaque publication. Absent : elle n'attend rien, ou son mod ne le dit pas.
    awaits: Awaits | None = None
    # Un programme tient sa conversation sans avoir démarré : une question de Claude Code l'arrête, à laquelle seule la personne répond, sur place.
    # `trust` : le dossier `cwd` n'est pas encore approuvé ; `screen` : une autre, à son écran. Absent : elle n'est pas arrêtée là.
    startup: Literal["trust", "screen"] | None = None

    @field_validator("sid")
    @classmethod
    def _sid(cls, value: str) -> str:
        if not SID.fullmatch(value):
            raise ValueError("identifiant complet de session attendu")
        return value

    @field_validator("role", "name")
    @classmethod
    def _short(cls, value: str | None) -> str | None:
        if value is not None and not is_short(value):
            raise ValueError("80 caractères au plus, lettres, chiffres, espace et « _.@- »")
        return value

    @field_validator("cwd")
    @classmethod
    def _cwd(cls, value: str | None) -> str | None:
        if value is not None and not (value.startswith("/") and is_line(value, 1024)):
            raise ValueError("cwd : chemin absolu, 1024 caractères au plus, sans caractère de contrôle")
        return value

    @field_validator("renders")
    @classmethod
    def _renders(cls, value: list[str] | None) -> list[str] | None:
        for one in value or []:
            if one != UNKNOWN_RENDER and not MACHINE.fullmatch(one):
                raise ValueError(f"renders : des noms de machine, ou « {UNKNOWN_RENDER} » pour un rendu inconnu")
        if value and len(set(value)) != len(value):
            raise ValueError("renders : chaque machine une seule fois")
        return value

    @field_validator("group")
    @classmethod
    def _group(cls, value: str | None) -> str | None:
        if value is not None and not GROUP.fullmatch(value):
            raise ValueError("nom de groupe : minuscules, chiffres, « _ » et « - »")
        return value


class Live(BaseModel):
    """Le programme qui envoie le direct de cette machine (yah/direct.py) : tourne-t-il, et ses réglages ouvrent-ils quelque chose ? Ni quels groupes, ni quelles sessions."""
    model_config = ConfigDict(extra="forbid", strict=True)
    active: bool
    allowed: bool


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sessions: list[Session] = Field(max_length=MAX_SESSIONS)
    # La version du mod sur le disque de la machine (plugin.json) ; absente pour un mod plus ancien.
    mod: str | None = Field(default=None, pattern=MOD_VERSION)
    live: Live | None = None


def is_open(session: dict, published_ms: int, now_ms: int) -> bool:
    return session.get("closedAt") is None and now_ms - published_ms < STALE_MS


def snapshots(conn, machine: str | None = None) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM session_snapshots WHERE %s::text IS NULL OR machine = %s ORDER BY machine", (machine, machine)
    ).fetchall()
    now, known = int(time.time() * 1000), Names(conn)
    return [
        {
            "machine": row["machine"],
            "seq": row["seq"],
            "published_at": ms(row["published_at"]),
            "stale": now - ms(row["published_at"]) >= STALE_MS,
            "mod": row["mod"],
            "live": row["live"],
            "sessions": [{**one, "role": one.get("role") and known.current(one["role"]), "open": is_open(one, ms(row["published_at"]), now)} for one in row["sessions"]],
        }
        for row in rows
    ]


@router.put("/machines/{machine}/sessions")
def publish(machine: str, snapshot: Snapshot, request: Request, me: str = Depends(machine_of)) -> dict:
    if machine != me:
        raise HTTPException(403, f"ce jeton est celui de la machine « {me} », pas de « {machine} »")
    sids = [one.sid for one in snapshot.sessions]
    # Une date à venir ferait passer une session pour la plus récente (reprise, tri) : refusée.
    soon = int(time.time() * 1000) + SKEW_MS
    if any(max(one.at, one.closedAt or 0, one.typedAt or 0, one.stateAt or 0) > soon for one in snapshot.sessions):
        raise HTTPException(422, "at, typedAt, stateAt et closedAt : pas plus de 5 minutes dans le futur")
    if len(sids) != len(set(sids)):
        raise HTTPException(422, "une session figure deux fois")
    with request.app.state.pool.connection() as conn, conn.transaction():
        # Une session appartient à la machine qui l'a publiée la première : une autre ne la reprend
        # pas (elle fermerait l'accès de sa vraie machine, auth.author_of).
        taken = conn.execute(
            """SELECT one->>'sid' AS sid, machine FROM session_snapshots, jsonb_array_elements(sessions) AS one
               WHERE machine <> %s AND one->>'sid' = ANY(%s) LIMIT 1""", (me, sids)).fetchone()
        if taken:
            raise HTTPException(409, f"la session {taken['sid']} est publiée par la machine « {taken['machine']} »")
        sessions = [one.model_dump() for one in snapshot.sessions]
        last = conn.execute("SELECT sessions FROM session_snapshots WHERE machine = %s FOR UPDATE", (me,)).fetchone()
        departures.note(conn, me, last["sessions"] if last else [], sessions)
        row = conn.execute(
            """INSERT INTO session_snapshots (machine, sessions, mod, live) VALUES (%s, %s, %s, %s)
               ON CONFLICT (machine) DO UPDATE SET sessions = excluded.sessions, mod = excluded.mod, live = excluded.live,
                   seq = nextval('yah_seq'), published_at = now()
               RETURNING seq""",
            (me, Jsonb(sessions), snapshot.mod, snapshot.live and Jsonb(snapshot.live.model_dump())),
        ).fetchone()
    request.app.state.marks.bump("sessions", row["seq"])
    return {"seq": row["seq"], "sessions": len(sids)}


@router.get("/sessions")
def read(request: Request, since: int = 0, _: str = Depends(machine_of)):
    """Les sessions de toutes les machines ; 304 sans lire la base si rien n'a été publié
    depuis le repère `since`."""
    mark = request.app.state.marks.get("sessions")
    if since >= mark:
        return Response(status_code=304)
    with request.app.state.pool.connection() as conn:
        machines, left = snapshots(conn), departures.listed(conn)
    return {"seq": max([mark, *(one["seq"] for one in machines)]), "machines": machines, "departures": left}
