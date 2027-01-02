"""Le service en ligne : plusieurs personnes, chacune dans son espace, derrière une seule adresse. Lancé par `yah.host:create_host` ;
une installation à une seule personne se passe de lui (app.create_app).

Un espace est une application entière sur sa propre base, jointe par un rôle à elle. Ce module dit seulement à qui va chaque requête :

- /entrer, /entrer/retour, /sortir, /compte, /health : à lui ;
- /personnes : ce que deux personnes se demandent (between.py) ; /projets : les projets qu'elles partagent (projects_page.py) ;
- /groupes : un humain dans un groupe d'une autre personne (groups_page.py), éteint sans YAH_HUMANS ;
- /o/<organisation>/… : la même chose que sans ce préfixe, dans l'organisation nommée, si elle est à cette personne. Sans préfixe : la sienne ;
- /api/organisations : celles d'une personne, avec leur adresse ;
- /api/membres : les membres de l'organisation d'une personne (members_page.py), éteint sans YAH_PLACES ;
- /invitation, /groupes/invitations : inviter une personne dans un groupe par un lien (entry_page.py), éteint sans YAH_INVITATIONS ;
- /mcp : l'assistant d'une personne (assistant.py), par un jeton du service de connexion fait pour cette adresse ;
- /m/<espace>/… : une machine de cet espace. Son jeton est sa seule garde ; aucune personne n'y est reconnue ;
- la seconde adresse d'un espace, si elle est réglée : ses machines, derrière Cloudflare Access (door.py) ;
- tout le reste : la personne connectée, dans son espace. Aucun jeton n'y est lu.

Réglages, en plus de ceux de settings.py et d'oidc.py :
YAH_COMMONS_DATABASE_URL  la base du commun (commons/), sous le rôle du service
YAH_HUMANS                facultatif, « 1 » : une personne peut en faire entrer une autre dans un de ses groupes
YAH_INVITATIONS           facultatif, « 1 », avec YAH_HUMANS : inviter une personne dans un groupe par un lien
YAH_ASSISTANTS            facultatif, « application=Nom », séparées par des virgules : les assistants qu'une personne peut laisser entrer sur /mcp
YAH_MAIL_…                facultatifs, ensemble : le récapitulatif par e-mail (post.py)
YAH_SPACES                un fichier JSON : [{"name", "account", "database", "workspace_root", "timezone"}], un par espace
"""
import asyncio
import contextlib
import json
import functools
import os
import re
import threading
import time
import urllib.parse
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import anyio
from importlib.resources import files

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from psycopg import DatabaseError, ProgrammingError
from psycopg.conninfo import conninfo_to_dict

from . import account_page, assistant, auth, awaiting, between, commons, door as doors, entry_page, grants, groups_page, guest_api, members_page, post, projects_page, rpc, settings
from .app import create_app, say_busy
from .bodies import Bodies
from .commons import assistants as allowing, mailings, signin
from .db import BUSY, make_pool, pending
from .entry import Known, login_link, people_from_env
from .journal import Journal
from .limits import Tries, network
from .lost import say_lost
from .oidc import FAILED, Oidc
from .push import Push
from .routes.edit import HEADERS, respond, same_origin
from .routes.login import HOME, local
from .routes.shell import shell
from .routes.site import asset
from .rules import PERSON
from .space import Space, enter
from .forms import Inside, for_app, reading
from .ui import note
from .ui_login import account_page as account_html, signin_page

COOKIE, LEAVING = "__Host-yah", signin.LEAVING
METADATA = "/.well-known/oauth-protected-resource"
# Les images de l'onglet, montrées dès la page de connexion.
ICONS = ("/icon-192.png", "/icon-512.png", "/apple-touch-icon.png")
# Le script des pages d'une invitation, ouvertes avant toute connexion (ui_invite.py).
SCRIPT = "/invitation.js"
GATE = {*ICONS, SCRIPT, "/health", "/login", "/entrer", "/entrer/aller", "/entrer/retour", "/sortir", "/app/assets/{name}", "/compte", "/compte/assistant", "/compte/courriel", "/compte/sortir-partout", "/mcp", METADATA, f"{METADATA}/mcp"} | between.PATHS | projects_page.PATHS | groups_page.PATHS | entry_page.PATHS | members_page.PATHS | account_page.PATHS | guest_api.PATHS | {groups_page.API, "/api/organisations"}
MACHINES, ORGS = "/m/", "/o/"
ASSETS = "/app/assets/"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")
FIELDS = {"name", "account", "database", "workspace_root", "timezone"}
# Un compte fermé cesse aussi pour ses machines, dans ce délai (celui d'un jeton : auth.py).
OPEN_TTL_S = 60.0
# Ce que l'aiguillage dit à l'application d'un espace, dans le scope de la requête ; aucun client ne peut l'écrire.
WHO = "yah.person"
# De même : cette connexion, ou ce compte pour une machine, vaut-elle encore ?
STILL = "yah.still"
# Les corps que lit l'aiguillage, en octets.
SMALL, LONGER = 16 * 1024, 64 * 1024
BY_PATH = {"/mcp": LONGER, f"{between.HOME}/demander": LONGER, f"{between.HOME}/geste": LONGER,
           f"{projects_page.HOME}/ajouter": LONGER, f"{projects_page.HOME}/geste": LONGER,
           f"{guest_api.API}/demander": LONGER, f"{guest_api.API}/geste": LONGER,
           f"{groups_page.HOME}/demander": LONGER, f"{groups_page.HOME}/geste": LONGER}
# Une machine s'inscrit et prend ses jetons quand une personne peut l'approuver : cette page reste à faire.
# Ce qui se sert sous le préfixe d'une seconde organisation : l'API et les fichiers de l'application. Une page s'y ajoute quand tous ses liens portent le préfixe.
PREFIXED = ("/api/", "/app/")
# Les pages de l'application, dont les liens le portent (site/src/lib/prefix.test.ts), et les adresses qui y renvoient ; le second lot éteint, plusieurs sont encore des
# pages du serveur. « _ » n'a que la sienne (manage.show_project).
APP_PAGES = re.compile(r"/(a-faire|taches|groupe|equipe)(/[^/]+)?|/equipe/[^/]+/fiche|/groupe/[^/]+/agent|/(conversation|ecran|role)/[^/]+|/reglages|/archives|/recherche|/modeles|/(boite|demande)/\d+|/projet/(?!_(/|$))[^/]+(/role)?")
DEVICES = {"/push/subscriptions", "/push/subscriptions/remove", "/push/test"}
SHUT = {"/machines/enrol", "/machines/token"}
UNKNOWN = "jeton inconnu ou révoqué"
HEALTH_S = 30.0
# Les requêtes qu'un espace traite à la fois, celles de ses machines à part de celles de la personne : une de plus attend, sans prendre la place des
# autres. SPARE : les fils d'exécution qui restent à l'aiguillage, en plus de ces places.
FROM_MACHINES, FROM_PERSON, WAIT_S, SPARE = 6, 4, 5.0, 40
# Les jetons qu'on vérifie à la fois pour les adresses qui ont épuisé leurs essais, tous espaces confondus.
SUSPECTS = 2


@dataclass(frozen=True)
class Place:
    """Un espace réglé dans YAH_SPACES."""
    name: str
    account: int
    database: str
    workspace_root: str
    timezone: ZoneInfo
    # La première organisation de ce compte : la seule où d'autres personnes entrent.
    is_home: bool


def places(path: str, commons_url: str) -> list[Place]:
    """Un fichier illisible ou ambigu arrête le démarrage : deux espaces ne partagent ni base, ni rôle de base ; le commun a les siens. Les bases se
    comparent à leur nom seul : la même machine a plusieurs adresses. Un espace de plus pour un
    compte se dit (`"home": false`) : ni l'ordre des lignes, ni le retrait de l'une n'ouvre l'autre aux personnes de la première."""
    try:
        given = json.loads(Path(path).read_text())
        if any(set(one) - {"home"} != FIELDS or type(one.get("home", False)) is not bool for one in given):
            raise ValueError(f"champs attendus : {', '.join(sorted(FIELDS))}")
        found = [Place(one["name"], one["account"], one["database"], settings.checked_root(one["workspace_root"]), ZoneInfo(one["timezone"]),
                       one.get("home", True)) for one in given]
        parts = [conninfo_to_dict(one) for one in (commons_url, *(one.database for one in found))]
        logins, bases = [one.get("user") for one in parts], [one.get("dbname") for one in parts]
    except (OSError, ProgrammingError, ValueError, TypeError, KeyError) as error:
        # Sans l'erreur entière : elle peut citer une adresse de base, donc un mot de passe.
        raise RuntimeError(f"YAH_SPACES : fichier refusé ({type(error).__name__})") from None
    if any(not NAME.fullmatch(one.name) or type(one.account) is not int for one in found):
        raise RuntimeError("YAH_SPACES : un nom en minuscules, chiffres et « - », et le numéro d'un compte")
    if None in (*logins, *bases) or any(len(set(each)) != len(each) for each in ([one.name for one in found], bases, logins)):
        raise RuntimeError("YAH_SPACES : un nom, une base et un rôle de base à soi par espace")
    if any([one.is_home for one in found if one.account == account].count(True) != 1 for account in {one.account for one in found}):
        raise RuntimeError("YAH_SPACES : chaque compte a un premier espace, un seul ; un autre à lui porte \"home\": false")
    return found


@dataclass(frozen=True)
class Opened:
    account: int
    # La première organisation de ce compte : celle de ses adresses sans préfixe, de ses liens et de ses invitations.
    is_home: bool
    app: FastAPI
    space: Space
    from_machines: asyncio.Semaphore
    from_person: asyncio.Semaphore


class ByAccount:
    """L'entrée d'un espace (entry.py) : l'aiguillage a déjà reconnu la personne, ou c'est une machine."""

    def __init__(self, name: str, takes_durable: bool = False):
        # Un jeton durable ne vaut que dans l'espace qui a une porte (door.py) ; ailleurs, une machine entre par sa clé.
        self.name, self.takes_durable = name, takes_durable

    def admit(self, request: Request) -> None:
        if WHO in request.scope:
            raise HTTPException(401, "une machine passe par l'adresse de son espace")

    def serve(self, request: Request) -> None:
        """L'aiguillage a reconnu la personne ou la machine avant d'entrer ici."""

    def still(self, request: Request) -> bool:
        return request.scope[STILL]()

    def person(self, request: Request) -> Known:
        """Un flux ouvert la redemande : sa connexion est relue chaque fois."""
        if WHO not in request.scope or not self.still(request):
            raise HTTPException(401, "cette page demande une personne connectée")
        return request.scope[WHO]

    def anyone(self, request: Request) -> Known:
        return self.person(request)

    def people(self) -> dict[str, str]:
        return {PERSON: self.name}


def gate(url: str, oidc: Oidc, opened: list[Place], spaces: dict[str, Opened], notifier: Push, assistants: dict[str, str], behind: frozenset[str], mailer: post.Mailer | None) -> FastAPI:
    """Ce que le service sert lui-même ; il ouvre aussi les espaces, chacun avec son horloge."""
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        async with contextlib.AsyncExitStack() as stack:
            pool = make_pool(url)
            stack.callback(pool.close)
            with pool.connection() as conn:
                grants.check_app_role(conn)
                if late := pending(conn, commons.SCHEMA):
                    raise RuntimeError(f"migrations du commun en retard : {', '.join(late)}")
                mailings.forget_others(conn, mailer.accounts if mailer else frozenset())
                names = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM accounts")}
            for one in opened:
                if one.account not in names:
                    raise RuntimeError(f"YAH_SPACES : « {one.name} » nomme un compte inconnu")
                space = Space(one.name, one.workspace_root, one.timezone, prefix="" if one.is_home else f"{ORGS}{one.name}")
                # Ailleurs que dans la première, aucune autre personne : ni demande à lui préparer, ni projet partagé, ni invitation.
                shared = {"propose": between.proposer(pool, one.account), "share": projects_page.sharer(pool, one.account), "invited": entry_page.waiting_of(pool, one.account),
                          "outside": between.outside_of(pool, one.account)} if one.is_home else {}
                inside = create_app(one.database, ByAccount(names[one.account], one.name in behind), notifier, space,
                                    leave=lambda name=one.name: spaces.pop(name, None), has_accounts=True, **shared)
                await stack.enter_async_context(inside.router.lifespan_context(inside))
                spaces[one.name] = Opened(one.account, one.is_home, inside, space, asyncio.Semaphore(FROM_MACHINES), asyncio.Semaphore(FROM_PERSON))
            enter(Space())
            anyio.to_thread.current_default_thread_limiter().total_tokens = SPARE + len(opened) * (FROM_MACHINES + FROM_PERSON)
            app.state.pool = pool
            sweep = entry_page.Sweep(pool, Inside(spaces))
            sweep.start()
            stack.callback(sweep.stop)
            if mailer:
                app.state.rounds = post.Rounds(mailer, pool, Inside(spaces))
                app.state.rounds.start()
                stack.callback(app.state.rounds.stop)
            yield
            spaces.clear()

    app = FastAPI(title="yah", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Bodies, by_path={path: BY_PATH.get(path, SMALL) for path in GATE})
    say_busy(app)
    say_lost(app)
    checked: list = [0.0, None]
    checking = threading.Lock()
    tries = Tries(20, 60, 60.0)

    def counted(request: Request) -> None:
        tries.count(request.client.host if request.client else "")

    @app.get("/health")
    def health() -> JSONResponse:
        """Le contrôle des droits coûte : il sert HEALTH_S, un seul à la fois ; pendant qu'il se refait, le dernier connu répond."""
        if checking.acquire(blocking=checked[1] is None):
            try:
                if time.monotonic() >= checked[0]:
                    checked[:] = [time.monotonic() + HEALTH_S, is_sound()]
            except DatabaseError:
                checked[:] = [time.monotonic() + HEALTH_S, False]
            finally:
                checking.release()
        return JSONResponse({"status": "ok" if checked[1] else "error"}, 200 if checked[1] else 503)

    def is_sound() -> bool:
        with app.state.pool.connection() as conn:
            role = conn.execute("SELECT current_user AS role").fetchone()["role"]
            wrong = [["commun"]] if any(grants.check(conn, role, commons.SCHEMA.tables, commons.SCHEMA.sequences)) else []
        for one in list(spaces.values()):
            with one.app.state.pool.connection() as conn:
                role = conn.execute("SELECT current_user AS role").fetchone()["role"]
                wrong += [["espace"]] if any(grants.check(conn, role)) else []
        # Un espace dont un autre service a pris la base n'est plus servi ici (recall.py) : les autres continuent, et cela se voit.
        return not wrong and len(spaces) == len(opened)

    @app.get("/entrer")
    def show(vers: str = HOME) -> HTMLResponse:
        return respond(signin_page(local(vers)))

    @app.get("/entrer/aller")
    def leave_for(request: Request, vers: str = HOME) -> RedirectResponse:
        """Toute connexion demande de prouver qui l'on est, second facteur compris : une session restée ouverte ailleurs ne suffit pas."""
        counted(request)
        with app.state.pool.connection() as conn:
            link, state = signin.start(conn, oidc, local(vers), again=True)
        answer = RedirectResponse(link, status_code=303, headers=HEADERS)
        keep(answer, LEAVING, state, signin.ROUND_S)
        return answer

    @app.get("/entrer/retour")
    def come_back(request: Request, state: str = "", code: str = ""):
        try:
            counted(request)
            with app.state.pool.connection() as conn:
                kept = signin.take(conn, state, request.cookies.get(LEAVING, ""))
            if kept["entry_id"]:
                answer = entry_page.came_back(app.state.pool, oidc, kept, code)
                entry_page.drop(answer, LEAVING)
                return answer
            if not code:
                raise HTTPException(401, FAILED)
            proven = oidc.prove(code, kept["nonce"], kept["verifier"])
            with app.state.pool.connection() as conn:
                token = signin.open_sitting(conn, proven.issuer, proven.sub, proven.at, kept["started"])
                if mailer:
                    mailings.keep_address(conn, proven.issuer, proven.sub, mailer.accounts, proven.address if post.ADDRESS.fullmatch(proven.address or "") else None)
                signin.leave(conn, request.cookies.get(COOKIE, ""))
        except HTTPException as error:
            answer = respond(signin_page(HOME, note("bad", f"{str(error.detail).capitalize()}.")), error.status_code)
        else:
            answer = RedirectResponse(kept["target"], status_code=303, headers=HEADERS)
            keep(answer, COOKIE, token, signin.SITTING_S)
        answer.delete_cookie(LEAVING, path="/", secure=True, httponly=True, samesite="lax")
        return answer

    @app.post("/sortir")
    def leave(request: Request) -> RedirectResponse:
        same_origin(request.headers.get("origin"))
        with app.state.pool.connection() as conn:
            signin.leave(conn, request.cookies.get(COOKIE, ""))
        answer = RedirectResponse("/entrer", status_code=303, headers=HEADERS)
        answer.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return answer

    def seated(request: Request, back: str = "/compte") -> signin.Sitting:
        with app.state.pool.connection() as conn:
            found = signin.sitting(conn, request.cookies.get(COOKIE, ""))
        if found is None:
            raise HTTPException(303, "connexion requise", headers={"Location": login_link(back)})
        return found

    @app.get("/login", include_in_schema=False)
    def usual(request: Request) -> RedirectResponse:
        """L'adresse qu'on tape de mémoire : l'entrée, ou l'accueil si la personne est déjà connectée."""
        seated(request, HOME)
        return RedirectResponse(HOME, status_code=303, headers=HEADERS)

    inside, known = Inside(spaces), for_app(seated)

    @app.get(f"{ASSETS}{{name}}", include_in_schema=False)
    def app_file(request: Request, name: str) -> Response:
        """Les fichiers de l'application, pour une personne sans espace à elle ; avec un espace, c'est lui qui les sert."""
        seated(request)
        return asset(name)

    @app.get("/compte")
    def account(request: Request) -> HTMLResponse:
        me = seated(request)
        if settings.has_screens_suite():
            return respond(shell())
        with app.state.pool.connection() as conn:
            allowed = allowing.opened(conn, me.account)
            mail = (mailings.of(conn, me.account) or {"address": None, "stopped_at": None}) if mailer and me.account in mailer.accounts else None
        return respond(account_html(me.name, [(client, name, allowed.get(client)) for client, name in assistants.items()], f"{settings.origin()}/mcp", mail,
                                    any(one.account == me.account for one in opened)))

    @app.post("/compte/courriel")
    async def stop_or_resume(request: Request) -> RedirectResponse:
        same_origin(request.headers.get("origin"))
        return await run_in_threadpool(change_mail, request, fields_in(await request.body()))

    def change_mail(request: Request, fields: dict[str, str]) -> RedirectResponse:
        me = seated(request)
        change = {"arreter": mailings.stop, "reprendre": mailings.resume}.get(fields.get("gesture", ""))
        if change is None or not mailer or me.account not in mailer.accounts:
            raise HTTPException(422, "geste inconnu")
        with app.state.pool.connection() as conn, conn.transaction():
            change(conn, me.account)
        return RedirectResponse("/compte#courriel", status_code=303, headers=HEADERS)

    @app.post("/compte/assistant")
    async def let_or_shut(request: Request) -> RedirectResponse:
        """Fermer se fait tout de suite ; ouvrir demande d'avoir prouvé qui l'on est il y a peu."""
        same_origin(request.headers.get("origin"))
        return await run_in_threadpool(change_assistant, request, fields_in(await request.body()))

    def change_assistant(request: Request, fields: dict[str, str]) -> RedirectResponse:
        me = seated(request)
        client, gesture = fields.get("client", ""), fields.get("gesture")
        if client not in assistants or gesture not in ("ouvrir", "fermer"):
            raise HTTPException(422, "application ou geste inconnu")
        if gesture == "ouvrir" and not me.is_fresh:
            return RedirectResponse("/entrer?vers=/compte", status_code=303, headers=HEADERS)
        with app.state.pool.connection() as conn:
            (allowing.let_in if gesture == "ouvrir" else allowing.shut_out)(conn, me.account, client)
        return RedirectResponse("/compte", status_code=303, headers=HEADERS)

    @app.get("/api/organisations")
    def organisations(request: Request) -> JSONResponse:
        """Pour l'application : `href` se met devant toute adresse d'un espace, `/api/…` compris ; pas devant une page du service. `isHome` : sa première, la seule où d'autres
        entrent. `waiting` : ce qui y attend un geste d'elle ; null, cet espace ne répond pas."""
        me = known(request)
        return JSONResponse([{"name": one.space.name, "href": f"{ORGS}{one.space.name}", "isHome": one.is_home, "waiting": waiting_in(one)}
                             for one in list(spaces.values()) if one.account == me.account], headers=HEADERS)

    def waiting_in(one: Opened) -> int | None:
        try:
            with reading(one) as conn:
                return awaiting.count(conn)
        except (DatabaseError, *BUSY):
            return None

    @app.post("/compte/sortir-partout")
    def leave_everywhere(request: Request) -> RedirectResponse:
        same_origin(request.headers.get("origin"))
        me = seated(request)
        if account_page.leave_everywhere(app.state.pool, inside, me.account):
            return RedirectResponse("/entrer", status_code=303, headers=HEADERS)
        return respond(signin_page(HOME, note("bad", "Tu es déconnecté partout, mais tes appareils reçoivent encore des notifications : reconnecte-toi et recommence.")), 503)

    def icon(name: str) -> Response:
        return Response((files("yah") / "static" / name).read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"})
    for path in ICONS:
        # Le nom vient de la liste, jamais de la requête.
        app.add_api_route(path, functools.partial(icon, path[1:]), include_in_schema=False)

    @app.get(SCRIPT, include_in_schema=False)
    def script() -> Response:
        return Response((files("yah") / "static" / SCRIPT[1:]).read_bytes(), media_type="text/javascript; charset=utf-8",
                        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})

    for pages in (between.pages, projects_page.pages, groups_page.pages, members_page.pages, guest_api.pages):
        app.include_router(pages(lambda: app.state.pool, seated, inside))
    app.include_router(account_page.pages(lambda: app.state.pool, seated, inside, assistants, mailer))
    def sit(answer: Response, request: Request, token: str) -> None:
        with app.state.pool.connection() as conn:
            signin.leave(conn, request.cookies.get(COOKIE, ""))
        keep(answer, COOKIE, token, signin.SITTING_S)
    app.include_router(entry_page.pages(lambda: app.state.pool, seated, Inside(spaces), oidc, counted, sit))
    calls, wrong = Tries(60, 60, 60.0), Tries(20, 60, 60.0)

    @app.get(METADATA)
    @app.get(f"{METADATA}/mcp")
    def resource() -> dict:
        return {"resource": f"{settings.origin()}/mcp", "resource_name": "yah", "authorization_servers": [oidc.issuer],
                "scopes_supported": [assistant.READ, assistant.WRITE], "bearer_methods_supported": ["header"]}

    @app.get("/mcp")
    def stream() -> Response:
        return rpc.no_stream()

    @app.post("/mcp")
    async def tools(request: Request) -> Response:
        """Le jeton d'abord : rien de ce qu'envoie un inconnu n'est lu."""
        found, allowed, name = await run_in_threadpool(admitted, request)
        try:
            message = json.loads(await request.body())
        except (ValueError, RecursionError):
            message = None

        def call(tool: str, arguments: dict) -> tuple[str, bool]:
            enter(found.space)
            return assistant.perform(found.app.state.pool, found.account, name, tool, arguments)
        answer = await run_in_threadpool(rpc.answer, message, "1", assistant.INSTRUCTIONS, allowed, call)
        answer.headers["Cache-Control"] = "no-store"
        return answer

    def admitted(request: Request) -> tuple[Opened, list[dict], str]:
        """L'espace, les outils permis et le nom de la personne dont c'est le jeton. Seuls les refus comptent : des assistants partagent
        une adresse. Un jeton qui ferait relire les clés du service de connexion se compte d'avance."""
        address = request.client.host if request.client else ""
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if is_costly := bool(token) and not oidc.knows(token):
            wrong.count(address)
        given = oidc.bearer(token, f"{settings.origin()}/mcp", assistants) if scheme.lower() == "bearer" and token else None
        if given is not None:
            with app.state.pool.connection() as conn:
                who = allowing.whose(conn, oidc.issuer, given.sub, given.client)
        if given is None or who is None:
            if not is_costly:
                wrong.count(address)
            raise HTTPException(401, "accès absent, fini ou fermé par la personne", headers={"WWW-Authenticate": f'Bearer resource_metadata="{settings.origin()}{METADATA}/mcp"'})
        if is_costly:
            wrong.forgive(address)
        found = next((one for one in spaces.values() if one.account == who["id"] and one.is_home), None)
        allowed = assistant.definitions(set(given.scopes))
        if found is None or not allowed:
            raise HTTPException(403, "ce compte n'a pas encore d'espace" if found is None else "cet accès ne permet rien ici",
                                headers={"WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{assistant.READ} {assistant.WRITE}"'})
        calls.count(f"compte {found.account}")
        return found, allowed, who["name"]

    return app


def fields_in(body: bytes) -> dict[str, str]:
    try:
        return dict(urllib.parse.parse_qsl(body.decode(errors="replace"), max_num_fields=20))
    except ValueError:
        raise HTTPException(422, "formulaire illisible") from None


def keep(answer, name: str, value: str, seconds: int) -> None:
    answer.set_cookie(name, value, max_age=seconds, path="/", secure=True, httponly=True, samesite="lax")


class Host:
    def __init__(self, url: str, oidc: Oidc, opened: list[Place], notifier: Push, assistants: dict[str, str], door: doors.Door | None = None, mailer: post.Mailer | None = None):
        # Remplis à l'ouverture.
        self.spaces: dict[str, Opened] = {}
        # Ce qu'une adresse envoie : ses jetons refusés, et ses formulaires.
        self.wrong, self.sent = Tries(20, 60, 60.0), Tries(60, 180, 60.0)
        self.suspects = asyncio.Semaphore(SUSPECTS)
        doors.check(door, [one.name for one in opened])
        self.door = door
        # Derrière la porte : l'espace qu'elle nomme, et les autres organisations de la même personne.
        keeper = next((one.account for one in opened if door and one.name == door.space), None)
        self.behind = frozenset(one.name for one in opened if one.account == keeper)
        self.gate = gate(url, oidc, opened, self.spaces, notifier, assistants, self.behind, mailer)
        self.authority = settings.origin().partition("://")[2].encode()
        self.still_open: dict[int, float] = {}

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            return await self.gate(scope, receive, send)
        try:
            await self.route(scope, receive, send)
        except BUSY:
            # Avant l'application d'un espace, qui dit la même chose elle-même (app.say_busy).
            await refuse(scope, receive, send, "yah est occupé : réessayer", 503)

    async def route(self, scope, receive, send) -> None:
        asked = next((value for name, value in scope["headers"] if name == b"host"), b"")
        if self.door and asked == self.door.authority and scope["path"] != "/health":
            return await self.through_door(scope, receive, send)
        if scope["path"] != "/health" and asked != self.authority:
            return await refuse(scope, receive, send, "adresse inconnue", 421)
        if scope["type"] == "http" and scope["path"] in GATE:
            if scope["method"] == "POST" and scope["path"] != "/mcp" and (answer := await run_in_threadpool(self.unwelcome, Request(scope))):
                return await answer(scope, receive, send)
            return await self.gate(scope, receive, send)
        if scope["path"].startswith(MACHINES):
            return await self.machine(scope, receive, send)
        await self.person(scope, receive, send)

    def unwelcome(self, request: Request) -> Response | None:
        """Avant de lire un formulaire : il vient d'une page de yah, d'une personne connectée, et pas trop souvent."""
        try:
            self.sent.count(request.client.host if request.client else "")
            same_origin(request.headers.get("origin"))
        except HTTPException as error:
            return JSONResponse({"detail": error.detail}, error.status_code, {**HEADERS, "Connection": "close"})
        if request.url.path not in entry_page.OPEN and self.sitting(request.cookies.get(COOKIE, "")) is None:
            return RedirectResponse("/entrer", status_code=303, headers={**HEADERS, "Connection": "close"})
        return None

    async def machine(self, scope, receive, send) -> None:
        name, _, rest = scope["path"][len(MACHINES):].partition("/")
        # Un espace qui a une porte n'a pas d'autre adresse : son jeton durable n'en passe aucune sans elle.
        found = None if name in self.behind else self.spaces.get(name)
        await self.as_machine(found, f"/{rest}", scope, receive, send)

    async def through_door(self, scope, receive, send) -> None:
        if not scope["path"].startswith("/"):
            return await refuse(scope, receive, send, "adresse inconnue", 404)
        request, method = Request({**scope, "type": "http"}), scope.get("method", "SOCKET")
        name, path = self.door.space, scope["path"]
        if path.startswith(MACHINES):
            name, _, rest = path[len(MACHINES):].partition("/")
            path = f"/{rest}"
        if method == "GET" and "authorization" not in request.headers:
            # Une page : elle est à l'adresse du service, où la personne se connecte. Le chemin seul la suit.
            return await RedirectResponse(settings.origin() + urllib.parse.quote(scope["path"]), status_code=303, headers=HEADERS)(scope, receive, send)
        try:
            await run_in_threadpool(self.door.admit, request)
            if not doors.is_open(method, path):
                raise HTTPException(404, "aucune route de machine à cette adresse")
        except HTTPException as error:
            return await refuse(scope, receive, send, str(error.detail), error.status_code)
        await self.as_machine(self.spaces.get(name) if name in self.behind else None, path, scope, receive, send)

    async def as_machine(self, found: Opened | None, path: str, scope, receive, send) -> None:
        headers = [one for one in scope["headers"] if one[0] != b"cookie"]

        async def check() -> None:
            await run_in_threadpool(self.is_from, found, path, scope, dict(headers).get(b"authorization", b"").decode("latin-1"))
        # Un espace inconnu, un compte fermé, un jeton d'ailleurs et une requête sans jeton ont la même réponse. Le jeton se lit dans la base de
        # l'espace : sa place se prend d'abord.
        if found is None:
            try:
                await check()
            except HTTPException as error:
                return await refuse(scope, receive, send, str(error.detail), error.status_code)
        sure: Callable[[], Awaitable[None]] | None = check
        if self.wrong.is_over((scope.get("client") or [""])[0]):
            # Un bon jeton passe encore de cette adresse ; les mauvais attendent entre eux, sans tenir une place de l'espace.
            try:
                await asyncio.wait_for(self.suspects.acquire(), WAIT_S)
            except TimeoutError:
                return await refuse(scope, receive, send, "trop d'essais : attendre une minute", 429)
            try:
                await check()
            except HTTPException as error:
                return await refuse(scope, receive, send, str(error.detail), error.status_code)
            finally:
                self.suspects.release()
            sure = None
        await inside(found, found.from_machines, sure, {**scope, "path": path, "raw_path": urllib.parse.quote(path).encode(), "headers": headers, STILL: lambda: self.is_open(found.account)}, receive, send)

    def is_from(self, found: Opened | None, path: str, scope, authorization: str) -> None:
        """Seuls les refus comptent : un bon jeton passe, quoi que d'autres aient essayé de son adresse."""
        address = (scope.get("client") or [""])[0]
        scheme, _, token = authorization.partition(" ")
        try:
            if found is None or path in SHUT or scheme.lower() != "bearer" or not token or not self.is_open(found.account):
                raise HTTPException(401, UNKNOWN)
            auth.held(found.app, token, network(address))
        except HTTPException:
            self.wrong.count(address)
            raise

    async def person(self, scope, receive, send) -> None:
        request = Request({**scope, "type": "http"})
        token = request.cookies.get(COOKIE, "")
        found = await run_in_threadpool(self.sitting, token)
        if found is None:
            if scope["type"] == "http" and scope["method"] == "GET":
                target = scope["path"] + (f"?{request.url.query}" if request.url.query else "")
                return await RedirectResponse(login_link(target), status_code=303, headers=HEADERS)(scope, receive, send)
            return await refuse(scope, receive, send, "connexion expirée : revenir sur la page et se reconnecter")
        space, path = next((one for one in self.spaces.values() if one.account == found.account and one.is_home), None), scope["path"]
        if path.startswith(ORGS):
            # Celle d'une autre personne, et celle qui n'existe pas, ont la même réponse ; les pages du service (GATE) n'ont pas de préfixe.
            name, _, rest = path[len(ORGS):].partition("/")
            space, path = self.spaces.get(name), f"/{rest}"
            if space is None or space.account != found.account or path in GATE:
                return await refuse(scope, receive, send, "aucune organisation à cette adresse", 404)
            if not space.is_home and not is_prefixed(scope, path):
                # Ces pages n'existent que pour la première organisation.
                return await refuse(scope, receive, send, "cette page n'existe pas encore pour cette organisation", 404)
        if space is None:
            if settings.has_screens_suite() and scope["type"] == "http" and scope["method"] == "GET" and path.startswith(ASSETS):
                return await self.gate(scope, receive, send)
            # Sans espace à elle, ses pages sont celles des groupes où d'autres l'ont fait entrer.
            if settings.has_humans() and scope["type"] == "http" and scope["method"] == "GET":
                return await RedirectResponse(groups_page.HOME, status_code=303, headers=HEADERS)(scope, receive, send)
            return await refuse(scope, receive, send, "ce compte n'a pas encore d'espace", 403)
        headers = [one for one in scope["headers"] if one[0] not in (b"cookie", b"authorization")]
        if not space.is_home:
            send = staying(space.space.prefix, send)
        await inside(space, space.from_person, None, {**scope, "path": path, "raw_path": urllib.parse.quote(path).encode(), "headers": headers, WHO: Known(found.name, f"compte {found.account}", is_fresh=found.is_fresh), STILL: lambda: self.sitting(token) is not None}, receive, send)

    def sitting(self, token: str) -> signin.Sitting | None:
        if not token:
            return None
        with self.gate.state.pool.connection() as conn:
            return signin.sitting(conn, token)

    def is_open(self, account: int) -> bool:
        if time.monotonic() < self.still_open.get(account, 0.0):
            return True
        with self.gate.state.pool.connection() as conn:
            found = conn.execute("SELECT 1 FROM accounts WHERE id = %s AND closed_at IS NULL", (account,)).fetchone()
        if found:
            self.still_open[account] = time.monotonic() + OPEN_TTL_S
        return bool(found)


def is_prefixed(scope, path: str) -> bool:
    """Cette adresse d'une seconde organisation se sert-elle ? Une page n'y est que lue : ses gestes passent par l'API."""
    if path.startswith(PREFIXED):
        return True
    if not settings.has_screens_suite() or scope["type"] != "http":
        return False
    return path in DEVICES if scope["method"] == "POST" else scope["method"] == "GET" and APP_PAGES.fullmatch(path) is not None


def staying(prefix: str, send):
    """Un renvoi vers une page de cette organisation y reste."""
    async def said(message) -> None:
        if message["type"] == "http.response.start":
            message = {**message, "headers": [(name, prefix.encode() + value if name.lower() == b"location" and is_own(value.decode("latin-1")) else value) for name, value in message.get("headers", [])]}
        await send(message)
    return said


def is_own(target: str) -> bool:
    return target.startswith("/") and not target.startswith(("//", ORGS)) and re.split(r"[?#]", target)[0] not in GATE


async def inside(found: Opened, slots: asyncio.Semaphore, check: Callable[[], Awaitable[None]] | None, scope, receive, send) -> None:
    """Dans l'espace, `check` passé. Une requête y tient une place jusqu'à sa réponse ; un flux et une socket la rendent dès qu'ils s'ouvrent."""
    try:
        await asyncio.wait_for(slots.acquire(), WAIT_S)
    except TimeoutError:
        return await refuse(scope, receive, send, "trop de requêtes à la fois : réessayer", 503)
    is_held = True

    def give_back() -> None:
        nonlocal is_held
        if is_held:
            is_held = False
            slots.release()

    async def noted(message) -> None:
        if message["type"] in ("http.response.start", "websocket.accept", "websocket.close"):
            give_back()
        await send(message)
    try:
        if check:
            try:
                await check()
            except HTTPException as error:
                return await refuse(scope, receive, noted, str(error.detail), error.status_code)
        await found.app(scope, receive, noted)
    finally:
        give_back()


async def refuse(scope, receive, send, said: str, status: int = 401) -> None:
    if scope["type"] == "websocket":
        return await send({"type": "websocket.close", "code": 4403})
    await JSONResponse({"detail": said}, status, HEADERS)(scope, receive, send)


def create_host(oidc: Oidc | None = None, notifier: Push | None = None, door: doors.Door | None = None, mailer: post.Mailer | None = None):
    settings.check()
    mailer = mailer or post.from_env()
    missing = [name for name in ("YAH_COMMONS_DATABASE_URL", "YAH_SPACES") if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"réglages manquants : {', '.join(missing)} (yah/host.py les décrit)")
    if not settings.origin().startswith("https://"):
        raise RuntimeError("YAH_ORIGIN : le service en ligne n'est servi qu'en https")
    return Journal(Host(os.environ["YAH_COMMONS_DATABASE_URL"], oidc or Oidc.from_env(wants_address=mailer is not None), places(os.environ["YAH_SPACES"], os.environ["YAH_COMMONS_DATABASE_URL"]), notifier or Push.from_env(),
                        people_from_env("YAH_ASSISTANTS", is_email=False), door or doors.from_env(), mailer))
