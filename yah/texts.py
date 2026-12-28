"""Écrire un texte : le brief ou l'en cours d'un groupe, la fiche d'un rôle. Les mêmes règles valent
pour l'API, un lot (/batch) et la page d'édition."""
from fastapi import HTTPException, Request

from . import actors, projects, reservations
from .auth import Author
from .documents import Text, append, check_version
from .locks import lock
from .rules import MAX_CHARS, Refused, check_no_private_key, check_text, folder_in

WRITABLE = ("brief", "chantier", "role")


def check_form(text: Text, body: str, author: Author) -> None:
    """Ce qui se vérifie sans la base : la forme du texte et l'en-tête de rôle."""
    check_text(body, text.label)
    most = MAX_CHARS[text.kind]
    if len(body) > most:
        raise Refused(f"{text.label} : {most:,} caractères au plus ({len(body):,} reçus) : raccourcis-le".replace(",", " "))
    check_no_private_key(body, text.label)
    if text.kind == "brief" and folder_in(body) is not None:
        raise Refused("brief : le dossier de travail se déclare par PUT /projects/{groupe} (folder), pas dans le texte")
    if author.role is None:
        raise HTTPException(400, "en-tête Yah-Role attendu : on sait toujours quel rôle a changé une consigne")


def resolve(conn, text: Text) -> Text:
    """Le même texte, désigné par l'identifiant de son rôle : on l'a nommé, peut-être d'un ancien nom."""
    role = actors.named(conn, text.name) if text.kind == "role" else None
    return Text(text.group, "role", role["name"], role["name_key"]) if role else text


def write(conn, text: Text, body: str, author: Author, expected: int) -> dict:
    """L'écriture, dans la transaction de `conn` : verrous, droits, version, puis la nouvelle version."""
    text = resolve(conn, text)
    lock(conn, text.lock)
    reservations.check_group(conn, text.group, author.machine)
    if text.kind == "role":
        return write_card(conn, text, body, author, expected)
    project = projects.project_of(conn, text.group)
    if project["status"] != "active":
        raise HTTPException(409, f"le groupe « {text.group} » est archivé : le rouvrir d'abord (PUT /projects/{text.group})")
    if text.kind == "chantier":
        projects.check_is_manager(actors.chart(conn), text.group, author)
    live = text.live(conn)
    check_version(expected, live["version"] if live else 0)
    row = append(conn, text, body, author)
    projects.touch(conn, text.group)
    return row


def write_card(conn, text: Text, body: str, author: Author, expected: int) -> dict:
    role = actors.get(conn, text.name_key)
    if role is None or role["kind"] != "role":
        raise HTTPException(404, f"rôle inconnu : « {text.name} » ; le créer d'abord par PUT /actors/{{rôle}}")
    if actors.home_of(role) != text.group:
        raise HTTPException(409, f"le rôle « {role['name']} » vit dans le groupe « {actors.home_of(role)} » : "
                                 "sa fiche ne s'écrit que là")
    if role["status"] != "active":
        raise HTTPException(409, f"le rôle « {role['name']} » est archivé : le rouvrir d'abord (PUT /actors/{{rôle}})")
    live = text.live(conn)
    check_version(expected, live["version"] if live else 0)
    row = append(conn, text, body, author)
    actors.touch(conn, [role["name_key"]])
    return row


def save(request: Request, text: Text, body: str, author: Author, expected: int) -> dict:
    """Une écriture seule : sa transaction, puis les repères qu'elle fait avancer."""
    check_form(text, body, author)
    with request.app.state.pool.connection() as conn, conn.transaction():
        row = write(conn, text, body, author, expected)
    request.app.state.marks.advance("documents", "actors", "projects")
    return row
