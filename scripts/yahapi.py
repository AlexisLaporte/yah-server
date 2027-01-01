"""L'appel à yah des scripts, en Python seul. L'environnement donne l'adresse et l'identité :

  YAH_URL                     par exemple https://yah.exemple.org
  YAH_TOKEN                   le jeton de la machine
  YAH_SESSION, YAH_ROLE       la session qui écrit (l'auteur des versions) et son rôle
  CF_ACCESS_CLIENT_ID, CF_ACCESS_CLIENT_SECRET   le jeton de service Cloudflare Access
"""
import json
import os
import sys
import uuid
import urllib.error
import urllib.parse
import urllib.request


def env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} manque")
    return value


def from_machine(role: str, path: str = "~/.config/yah/client.json") -> None:
    """Pour un programme de ce rôle, lancé sur sa machine : la connexion est celle que l'extension y garde déjà, lue ici et montrée nulle part. Il n'a donc pas de
    jeton à lui. Ce qu'il écrit porte un identifiant fixe, qui n'est celui d'aucune session."""
    with open(os.path.expanduser(path)) as file:
        kept = json.load(file)
    os.environ.update(YAH_URL=kept["url"], YAH_TOKEN=kept["token"], CF_ACCESS_CLIENT_ID=kept["accessId"], CF_ACCESS_CLIENT_SECRET=kept["accessSecret"],
                      YAH_ROLE=role, YAH_SESSION=str(uuid.uuid5(uuid.NAMESPACE_URL, f"yah:programme:{role}")))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Cloudflare Access renvoie vers sa page de connexion (302) une requête sans jeton valable :
    la suivre rendrait une page HTML en 200. La redirection reste une erreur, dite telle quelle."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def call(method: str, path: str, body: dict | None = None, **headers) -> tuple[int, object, dict]:
    request = urllib.request.Request(
        env("YAH_URL").rstrip("/") + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {env('YAH_TOKEN')}",
            "Yah-Session": env("YAH_SESSION"),
            # Un en-tête ne porte que de l'ASCII : le rôle passe encodé en pourcent, yah le décode.
            "Yah-Role": urllib.parse.quote(env("YAH_ROLE")),
            "CF-Access-Client-Id": env("CF_ACCESS_CLIENT_ID"),
            "CF-Access-Client-Secret": env("CF_ACCESS_CLIENT_SECRET"),
            "Content-Type": "application/json",
            # Cloudflare refuse l'agent par défaut de urllib (erreur 1010).
            "User-Agent": "yah-scripts",
            **headers,
        },
    )
    try:
        with OPENER.open(request, timeout=30) as answer:
            return answer.status, answer.headers, decode(answer.read())
    except urllib.error.HTTPError as error:
        if 300 <= error.code < 400:
            return error.code, error.headers, {"detail": "Cloudflare Access renvoie vers sa connexion : jeton de "
                                                         f"service absent ou refusé ({error.headers.get('Location', '')[:120]})"}
        return error.code, error.headers, decode(error.read())


def decode(raw: bytes) -> dict:
    """Le corps JSON de yah ; une page d'erreur d'un intermédiaire (Cloudflare) est rendue telle quelle."""
    try:
        return json.loads(raw or b"{}")
    except ValueError:
        return {"detail": raw[:300].decode(errors="replace")}
