"""Inviter une personne dans un groupe par un lien, et son arrivée, dans le service en ligne (host.py). Ce qu'en garde le commun : commons/entries.py ;
le rendu : ui_invite.py.

Éteint sans YAH_INVITATIONS=1 (et YAH_HUMANS=1) : toutes ces adresses répondent alors 404, et un aller commencé n'aboutit pas.
Le secret du lien est après le « # » : le navigateur le rend par un POST, puis le garde dans un cookie que la page ne lit pas. Il n'est dans aucune adresse.
"""
import datetime
import json
import logging
import re
import threading
import urllib.parse
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import forms, gestures, humans, leaving, members, projects, settings, threads, ui_groups, ui_invite
from .commons import entries, links, signin
from .db import BUSY
from .forms import Inside, first, number, said_by
from .gestures import Speaker
from .locks import CHART, lock
from .post import ADDRESS
from .routes.edit import HEADERS, respond, same_origin
from .rules import PERSON, Refused
from .ui import note, project_link

log = logging.getLogger("yah")
HOME, INVITES, DRAFT, CANCEL, NAME = "/invitation", "/groupes/invitations", "/groupes/inviter", "/groupes/invitations/annuler", "/invitation/nom"
LEAVE = "/invitation/aller"
# Ouvertes sans être connecté : la personne n'a pas encore de compte.
OPEN = {HOME, LEAVE, NAME}
PATHS = OPEN | {INVITES, DRAFT, CANCEL}
# Le secret du lien, le temps de créer son compte ; la preuve de son arrivée ; le formulaire de l'inviteur, le temps de prouver qui il est.
SECRET, ARRIVED, KEPT = "__Host-yah-lien", "__Host-yah-arrivee", "__Host-yah-inviter"
SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")
KEPT_S, SWEEP_S = 600, 600.0
BUSY_SAID = note("bad", "Cet espace est occupé : recommence dans un instant.")
NAME_SAID = "choisis un autre nom : celui-ci ne peut pas servir ici"


def lit() -> None:
    if not settings.has_invitations():
        raise HTTPException(404, "aucune page à cette adresse")


def crew(group: str) -> str:
    return f"{project_link(group)}?voir=equipe"


def keep(answer, name: str, value: str, seconds: int) -> None:
    answer.set_cookie(name, value, max_age=seconds, path="/", secure=True, httponly=True, samesite="lax")


def drop(answer, *names: str) -> None:
    for name in names:
        answer.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")


def refused_link() -> HTMLResponse:
    answer = respond(ui_invite.refused_link(), 403)
    drop(answer, SECRET, ARRIVED)
    return answer


def device(agent: str) -> str:
    """Ce que dit le navigateur, et qui ne prouve rien ; jamais recopié tel quel."""
    where = next((said for sign, said in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Macintosh", "Mac"), ("Linux", "Linux")) if sign in agent), None)
    what = next((said for sign, said in (("Edg", "Edge"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("Chrome", "Chrome"), ("CriOS", "Chrome"), ("Safari", "Safari")) if sign in agent), None)
    return " sur ".join(one for one in (what, where) if one) or "appareil inconnu"


class Sweep(threading.Thread):
    """Même si personne ne revient, l'adresse d'une invitation finie s'efface, et le lien d'une entrée jamais finie se coupe.
    Qui a perdu son lien sort des groupes où il était encore inscrit (leaving.py)."""

    def __init__(self, pool, inside: Inside):
        super().__init__(name="yah-entrees", daemon=True)
        self.pool, self.inside, self.stopped = pool, inside, threading.Event()

    def run(self) -> None:
        while True:
            self.tick()
            if self.stopped.wait(SWEEP_S):
                return

    def tick(self) -> None:
        try:
            with self.pool.connection() as conn:
                entries.forget(conn)
                left = entries.made_links(conn)
        except Exception as error:
            return log.error("effacement des invitations finies raté : %s", type(error).__name__)
        for one in left:
            try:
                loosen(self.pool, self.inside, one["author"], one["account"])
            except Exception as error:
                log.error("lien d'une invitation finie pas relu : %s", type(error).__name__)
        leaving.sweep(self.pool, self.inside)

    def stop(self) -> None:
        self.stopped.set()
        self.join()


def loosen(pool, inside: Inside, author: int, account: int) -> None:
    """Coupe le lien né d'une invitation quand ce compte n'est plus dans aucun groupe de la personne : sans lui, il ne voit même plus son nom."""
    with pool.connection() as conn, conn.transaction():
        links.begin(conn)
        link = entries.made_link(conn, author, account)
        if link is None:
            return
        with inside.opened(author) as space:
            if members.of(space, account, link) or members.alone(space, account, link):
                return
        links.cut(conn, author, link)


def check_group(inside: Inside, account: int, group: str) -> None:
    with inside.opened(account) as conn:
        if group not in humans.groups(conn):
            raise HTTPException(404, "groupe inconnu ou archivé")


def take_out(inside: Inside, author: int, account: int, group: str) -> None:
    with inside.opened(author, writes=True) as conn:
        if any(one.account == account and one.group == group for one in members.members(conn)):
            humans.remove(conn, account, group, Speaker(PERSON, "page", None, f"compte {author}"))


def invited(conn, inside: Inside, account: int, group: str, address: str) -> tuple[str, datetime.datetime]:
    """(le lien à envoyer, sa fin), pour la personne de l'espace qui vient de prouver qui elle est : le lien n'est montré qu'ici."""
    if len(address) > 254 or not ADDRESS.fullmatch(address):
        raise Refused("cette adresse e-mail n'en est pas une")
    check_group(inside, account, group)
    secret, until = entries.invite(conn, account, group, address)
    return f"{settings.origin()}{HOME}#{secret}", until


def undone(pool, inside: Inside, author: int, row: dict) -> None:
    """Après une annulation (entries.cancel) : une entrée commencée ne laisse ni place, ni lien."""
    if row["used_by"]:
        take_out(inside, author, row["used_by"], row["group_name"])
        loosen(pool, inside, author, row["used_by"])


def waiting_of(pool, account: int) -> Callable[[str], tuple[list[dict], dict[int, str]] | None]:
    """Pour la page d'un groupe, dans son espace : ses invitations en cours, et l'appareil de qui est entré ; rien tant que c'est éteint."""
    def read(group: str):
        if not settings.has_invitations():
            return None
        with pool.connection() as conn:
            return entries.waiting(conn, account, group), entries.devices(conn, account, group)
    return read


def came_back(pool, oidc, kept: dict, code: str) -> RedirectResponse | HTMLResponse:
    """Le retour d'un aller parti d'une invitation : rien n'est créé ici, elle choisit encore d'entrer."""
    if not settings.has_invitations():
        return refused_link()
    try:
        if not code:
            raise HTTPException(401, "connexion abandonnée")
        proven = oidc.prove(code, kept["nonce"], kept["verifier"], wants_address=True)
    except HTTPException:
        # Abandonnée ou ratée : le lien n'a pas servi, sa page propose de recommencer.
        return RedirectResponse(HOME, status_code=303, headers=HEADERS)
    if proven.at < kept["started"] - signin.SKEW_S:
        return refused_link()
    try:
        with pool.connection() as conn, conn.transaction():
            token = entries.arrive(conn, kept["entry_id"], proven.issuer, proven.sub, proven.at, proven.address)
    except HTTPException:
        return refused_link()
    answer = RedirectResponse(NAME, status_code=303, headers=HEADERS)
    keep(answer, ARRIVED, token, entries.ARRIVAL_S)
    return answer


def pages(commons_pool: Callable, seated: Callable, inside: Inside, oidc, counted: Callable, sit: Callable) -> APIRouter:
    """`counted(request)` : 429 à qui essaie trop ; `sit(answer, request, token)` : pose la connexion d'une personne et ferme la précédente."""
    router = APIRouter(dependencies=[Depends(lit)])

    # ---------- Côté de la personne qui invite ----------

    @router.post(INVITES)
    async def invite(request: Request):
        """La personne de l'espace seule, qui a prouvé qui elle est il y a peu ; sinon, elle retrouve son formulaire rempli après l'avoir fait."""
        def work(conn, me, fields):
            group, address = first(fields, "group"), first(fields, "address")
            if not me.is_fresh:
                def prove(_):
                    answer = RedirectResponse(f"/entrer?vers={DRAFT}", status_code=303, headers=HEADERS)
                    keep(answer, KEPT, urllib.parse.quote(json.dumps([group[:200], address[:254]])), KEPT_S)
                    return answer
                return prove
            link, until = invited(conn, inside, me.account, group, address)

            def made(me):
                answer = respond(ui_invite.made(me, group, address, link, until))
                drop(answer, KEPT)
                return answer
            return made
        return await forms.act(request, commons_pool, seated, DRAFT, work,
                               lambda me, said, status, fields: respond(ui_invite.refused(me, first(fields, "group"), first(fields, "address"), said), status))

    @router.get(DRAFT)
    def draft(request: Request):
        me = seated(request, DRAFT)
        try:
            group, address = json.loads(urllib.parse.unquote(request.cookies.get(KEPT, "")))
            group, address = str(group), str(address)
        except (ValueError, TypeError):
            return RedirectResponse("/equipe", status_code=303, headers=HEADERS)
        return respond(ui_invite.refused(me, group, address, note("good", "C'est bien toi : clique sur « Inviter ».") if me.is_fresh else ""))

    @router.post(CANCEL)
    async def cancel(request: Request):
        def work(conn, me, fields):
            row = entries.cancel(conn, me.account, number(fields, "id"))

            def undo(me):
                undone(commons_pool(), inside, me.account, row)
                return RedirectResponse(crew(row["group_name"]), status_code=303, headers=HEADERS)
            return undo
        return await forms.act(request, commons_pool, seated, "/equipe", work,
                               lambda me, said, status, fields: respond(ui_invite.inviting(me, None, f"<h1>Invitation</h1>{said}"), status))

    # ---------- Côté de la personne invitée ----------

    def checked(read: Callable) -> dict:
        """L'invitation, si elle vaut encore et si son groupe est toujours là ; sinon, un seul refus."""
        with commons_pool().connection() as conn:
            row = read(conn)
        try:
            check_group(inside, row["author"], row["group_name"])
        except HTTPException:
            raise entries.refuse() from None
        return row

    @router.get(HOME)
    def landing() -> HTMLResponse:
        answer = respond(ui_invite.landing())
        answer.headers["Referrer-Policy"] = "no-referrer"
        return answer

    @router.post(HOME)
    async def read(request: Request) -> JSONResponse:
        """Qui invite, et où. Le lien n'est pas consommé ; page rechargée, le cookie rend le secret."""
        counted(request)
        try:
            given = json.loads(await request.body())
            secret = given["secret"]
        except (ValueError, KeyError, TypeError):
            raise entries.refuse() from None
        secret = secret if isinstance(secret, str) and secret else request.cookies.get(SECRET, "")
        if not SHAPE.fullmatch(secret):
            raise entries.refuse()
        row = await run_in_threadpool(checked, lambda conn: entries.by_secret(conn, secret))
        answer = JSONResponse({"inviter": row["inviter"], "group": row["group_name"], "next": LEAVE}, headers=HEADERS)
        keep(answer, SECRET, secret, signin.ARRIVING_S)
        return answer

    @router.get(LEAVE)
    def leave(request: Request):
        counted(request)
        try:
            row = checked(lambda conn: entries.by_secret(conn, request.cookies.get(SECRET, "")))
        except HTTPException:
            return refused_link()
        with commons_pool().connection() as conn:
            link, state = signin.start(conn, oidc, NAME, again=True, entry=row["id"])
        answer = RedirectResponse(link, status_code=303, headers=HEADERS)
        keep(answer, signin.LEAVING, state, signin.ARRIVING_S)
        return answer

    def arrival(request: Request) -> dict:
        return checked(lambda conn: entries.by_arrival(conn, request.cookies.get(ARRIVED, "")))

    def naming(row: dict, name: str, said: str = "", status: int = 200) -> HTMLResponse:
        with inside.opened(row["author"]) as conn:
            color = projects.project_of(conn, row["group_name"])["color"]
        return respond(ui_invite.naming(row["inviter"], row["group_name"], color, name, said), status)

    @router.get(NAME)
    def ask_name(request: Request) -> HTMLResponse:
        try:
            row = arrival(request)
        except HTTPException:
            return refused_link()
        with commons_pool().connection() as conn:
            known = entries.account_of(conn, row["issuer"], row["sub"])
        return naming(row, known["name"] if known else "")

    @router.post(NAME)
    async def enter(request: Request):
        """Le bouton : elle seule entre, une fois connectée."""
        same_origin(request.headers.get("origin"))
        try:
            fields = urllib.parse.parse_qs((await request.body()).decode(errors="replace"), max_num_fields=10)
        except ValueError:
            raise HTTPException(422, "formulaire illisible") from None
        return await run_in_threadpool(go_in, request, first(fields, "name"))

    def go_in(request: Request, name: str):
        counted(request)
        token = request.cookies.get(ARRIVED, "")
        try:
            row = arrival(request)
        except HTTPException:
            return refused_link()
        try:
            with commons_pool().connection() as conn:
                known = entries.account_of(conn, row["issuer"], row["sub"])
            with inside.opened(row["author"]) as conn:
                if not humans.is_free(conn, name, row["inviter"], known and known["id"]):
                    raise Refused(NAME_SAID)
            with commons_pool().connection() as conn, conn.transaction():
                links.begin(conn)
                taken = entries.take(conn, token, name)
            told = bring(taken, name, device(request.headers.get("user-agent", "")))
        except (Refused, *BUSY) as error:
            is_busy = isinstance(error, BUSY)
            return naming(row, name, BUSY_SAID if is_busy else said_by(error), 503 if is_busy else 422)
        except HTTPException as error:
            # Le nom a été pris entre la vérification et l'entrée : elle en choisit un autre, l'invitation est toujours à elle.
            return naming(row, name, said_by(Refused(NAME_SAID)), 409) if error.status_code == 409 else refused_link()
        with commons_pool().connection() as conn, conn.transaction():
            links.begin(conn)
            is_in = entries.finish(conn, taken["id"], taken["account"], device(request.headers.get("user-agent", "")))
            opened = is_in and signin.open_sitting(conn, row["issuer"], row["sub"], int(row["arrived_at"].timestamp()), row["arrived_at"].timestamp())
        if not is_in:
            take_out(inside, row["author"], taken["account"], row["group_name"])
            loosen(commons_pool(), inside, row["author"], taken["account"])
            return refused_link()
        if told:
            inside.notify(row["author"], told)
        answer = RedirectResponse(ui_groups.link_to(row["author"], row["group_name"]), status_code=303, headers=HEADERS)
        drop(answer, SECRET, ARRIVED)
        sit(answer, request, opened)
        return answer

    def bring(taken: dict, name: str, agent: str) -> dict | None:
        """Dans l'espace : elle entre, et la personne en est avertie d'un même geste. Rien si elle y était déjà, par un essai coupé."""
        author, account, group = taken["author"], taken["account"], taken["group_name"]
        with inside.opened(author, writes=True) as conn:
            # Deux essais simultanés : le second attend, puis trouve l'entrée faite.
            lock(conn, CHART)
            if any(one.group == group for one in members.of(conn, account, taken["link"])):
                return None
            humans.add(conn, account, taken["link"], name, group)
            there = next(one for one in members.of(conn, account, taken["link"]) if one.group == group)
            now = conn.execute("SELECT now() AS at").fetchone()["at"]
            text = (f"Entrée le {ui_invite.day(now)} par ton lien, depuis {agent} (d'après son navigateur : cela ne prouve rien).\n\n"
                    f"Si ce n'est pas la personne que tu attendais, retire son accès : {settings.origin()}{crew(group)}")
            made = gestures.open_thread(conn, Speaker(None, "page", None, None),
                                        gestures.Opening("demande", f"Est-ce bien {there.name[:40]} qui vient d'entrer dans «\u00a0{group[:50]}\u00a0» ?", text, actor=PERSON,
                                                         options=["Oui, c'est bien cette personne"]))
            return threads.header(made)
    return router
