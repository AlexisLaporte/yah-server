"""La PWA et ses notifications (yah/push.py).

Les fichiers de l'application installable (manifeste, icônes, service worker, le script des pages)
passent l'entrée comme tout yah (entry.py) : derrière Cloudflare Access, le navigateur de la personne y joint
son cookie (le manifeste est demandé avec `crossorigin="use-credentials"`). Ils ne portent
rien de la personne. L'inscription d'un appareil est un geste de la personne, comme /boite :
personne reconnue, même origine.
"""
import re
from importlib.resources import files
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..auth import served
from ..push import forget
from .edit import Person, person_of, same_origin

router = APIRouter()
STATIC = files("yah") / "static"
ASSETS = {
    "sw.js": ("text/javascript; charset=utf-8", "no-cache"),
    "push.js": ("text/javascript; charset=utf-8", "no-cache"),
    "manifest.webmanifest": ("application/manifest+json", "no-cache"),
    "icon-192.png": ("image/png", "max-age=86400"),
    "icon-512.png": ("image/png", "max-age=86400"),
    "apple-touch-icon.png": ("image/png", "max-age=86400"),
}


def asset(name: str) -> Response:
    kind, cache = ASSETS[name]
    return Response((STATIC / name).read_bytes(), media_type=kind,
                    headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


for _name in ASSETS:
    router.add_api_route(f"/{_name}", lambda name=_name: asset(name), methods=["GET"],
                          dependencies=[Depends(served)], include_in_schema=False)


# Les services de notification des navigateurs : yah n'envoie à aucun autre hôte (ni le réseau de la box,
# ni un serveur quelconque désigné par une inscription).
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
PUSH_SUFFIXES = (".push.apple.com", ".notify.windows.com")
HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


def push_endpoint(url: str) -> str:
    # urlsplit retire en silence tabulations et passages à la ligne : l'adresse vérifiée ne serait pas l'adresse gardée.
    if not url.isascii() or not url.isprintable() or " " in url:
        raise ValueError("point d'envoi illisible")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or parts.port not in (None, 443) or parts.username or parts.password or not HOST.fullmatch(host) or not (
            host in PUSH_HOSTS or host.endswith(PUSH_SUFFIXES)):
        raise ValueError("point d'envoi hors des services de notification des navigateurs")
    return url


class Keys(BaseModel):
    model_config = ConfigDict(extra="forbid")
    p256dh: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_=-]+$")
    auth: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_=-]+$")


class Subscription(BaseModel):
    """Ce que rend PushSubscription.toJSON() dans le navigateur, et un libellé de l'appareil."""
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(max_length=2048, pattern=r"^https://")
    expirationTime: int | None = None
    keys: Keys
    label: str | None = Field(default=None, max_length=200)

    _endpoint = field_validator("endpoint")(push_endpoint)


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(max_length=2048, pattern=r"^https://")

    _endpoint = field_validator("endpoint")(push_endpoint)


class Device(BaseModel):
    """L'un ou l'autre : son adresse d'envoi, ou l'empreinte que donne /api/settings."""
    model_config = ConfigDict(extra="forbid")
    endpoint: str | None = Field(default=None, max_length=2048, pattern=r"^https://")
    id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def one_of_them(self):
        if (self.endpoint is None) == (self.id is None):
            raise ValueError("donner endpoint ou id")
        return self


@router.post("/push/subscriptions", status_code=201, dependencies=[Depends(same_origin)])
def subscribe(subscription: Subscription, request: Request, person: Person = Depends(person_of)) -> dict:
    if request.app.state.push.vapid is None:
        raise HTTPException(503, "notifications non configurées sur le serveur (YAH_VAPID_PRIVATE_KEY)")
    with request.app.state.pool.connection() as conn:
        conn.execute(
            """INSERT INTO push_subscriptions (endpoint, p256dh, auth, person, label) VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (endpoint) DO UPDATE SET p256dh = excluded.p256dh, auth = excluded.auth,
                   person = excluded.person, label = excluded.label""",
            (subscription.endpoint, subscription.keys.p256dh, subscription.keys.auth, person.name, subscription.label))
    return {"endpoint": subscription.endpoint}


@router.post("/push/subscriptions/remove", dependencies=[Depends(same_origin)])
def unsubscribe(target: Device, request: Request, _: Person = Depends(person_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        gone = forget(conn, target.endpoint, target.id)
    return {"removed": gone}


@router.post("/push/test", dependencies=[Depends(same_origin)])
async def test(target: Endpoint, request: Request, person: Person = Depends(person_of)) -> dict:
    push = request.app.state.push
    if push.vapid is None:
        raise HTTPException(503, "notifications non configurées sur le serveur (YAH_VAPID_PRIVATE_KEY)")
    message = {"title": "yah · essai", "body": f"Les notifications arrivent sur cet appareil, {person.name}.",
               "url": "/a-faire", "tag": "yah-essai"}
    sent = await run_in_threadpool(push.deliver, request.app.state.pool, message, target.endpoint)
    if not sent:
        raise HTTPException(404, "cet appareil n'est pas inscrit, ou son service de notification a refusé l'envoi")
    return {"sent": sent}
