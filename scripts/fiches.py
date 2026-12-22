#!/usr/bin/env python3
"""Retoucher des textes de yah en bloc : les tirer dans un dossier, les modifier avec n'importe quel
outil (éditeur, sed), puis les renvoyer d'un coup. Tous passent, ou aucun.

  fiches.py pull <groupe>|tout <dossier>
  fiches.py push <dossier> [--dry-run]

pull écrit, pour chaque groupe :
  <dossier>/<groupe>/brief.md, current.md                    (ceux qui existent ; current : l'en cours)
  <dossier>/<groupe>/roles/<rôle>.md                         (fiches de rôle ; « _ » : rôles transverses)
et <dossier>/.yah.json, qui retient la version tirée de chaque texte. Le dossier doit être vide.

push envoie, en un seul lot (POST /batch), chaque texte modifié sur la version tirée, et chaque
nouvelle fiche (<groupe>/roles/<rôle>.md) d'un rôle qui existe déjà. Un rôle se crée, se déplace et
s'archive par PUT /actors/{rôle}, pas ici. Si l'un a changé dans yah
entre-temps, ou si yah en refuse un, rien n'est écrit : on retire et on recommence. Un fichier
supprimé du dossier ne supprime rien dans yah. Après un envoi réussi, .yah.json retient les nouvelles versions.

L'environnement donne l'adresse et l'identité : voir yahapi.py. Les versions écrites portent
YAH_SESSION et YAH_ROLE comme auteur.
"""
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from yahapi import call  # noqa: E402

MANIFEST = ".yah.json"
GROUP_TEXTS = ("brief", "current")


def place(doc: dict) -> str:
    """Le chemin relatif d'un texte dans le dossier."""
    if doc["kind"] == "role":
        return f"{doc['group']}/roles/{doc['role']}.md"
    return f"{doc['group']}/{doc['kind']}.md"


def text_at(relative: str) -> dict | None:
    """L'inverse de place() : groupe, genre et nom d'un chemin relatif ; None s'il ne désigne rien."""
    parts = relative.split("/")
    if len(parts) == 2 and parts[1].removesuffix(".md") in GROUP_TEXTS and parts[1].endswith(".md"):
        return {"group": parts[0], "kind": parts[1].removesuffix(".md"), "name": ""}
    if len(parts) == 3 and parts[1] == "roles" and parts[2].endswith(".md"):
        return {"group": parts[0], "kind": "role", "name": parts[2].removesuffix(".md")}
    return None


def read(path: str) -> dict:
    status, _, answer = call("GET", path)
    if status != 200:
        sys.exit(f"lecture de {path} : {status} {answer.get('detail', answer)}")
    return answer


def live_documents(which: str) -> list[dict]:
    """Les textes en vigueur d'un groupe, ou de tous : briefs, en cours et fiches des rôles actifs."""
    out = []
    for project in read("/projects")["projects"]:
        if project["status"] == "active" and which in ("tout", project["name"]):
            out += [read(f"/projects/{project['name']}/{kind}") for kind in GROUP_TEXTS if project[kind]]
    for actor in read("/actors?status=active")["actors"]:
        if actor["card"] and which in ("tout", actor["group"] or "_"):
            out.append(read(f"/actors/{urllib.parse.quote(actor['name'])}/card"))
    return out


def pull(which: str, folder: Path) -> None:
    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"{folder} n'est pas vide : tirer dans un dossier neuf")
    docs = live_documents(which)
    if not docs:
        sys.exit(f"rien dans yah pour « {which} »")
    manifest = {}
    for doc in docs:
        relative = place(doc)
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(doc["body"])
        manifest[relative] = {"version": doc["version"], "body": doc["body"]}
    (folder / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(f"{len(docs)} textes tirés dans {folder}")


def changes(folder: Path, manifest: dict) -> list[dict]:
    writes = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != MANIFEST):
        relative = path.relative_to(folder).as_posix()
        text = text_at(relative)
        if text is None:
            sys.exit(f"{relative} : ne désigne aucun texte de yah (voir l'aide : fiches.py)")
        body = path.read_text()
        known = manifest.get(relative)
        if known is not None and known["body"] == body:
            continue
        if known is None and text["kind"] != "role":
            sys.exit(f"{relative} : nouveau, mais seule une fiche de rôle se crée ici")
        writes.append({**text, "body": body, "version": known["version"] if known else 0, "path": relative})
    return writes


def push(folder: Path, dry: bool) -> None:
    manifest_path = folder / MANIFEST
    if not manifest_path.exists():
        sys.exit(f"pas de {MANIFEST} dans {folder} : tirer d'abord (pull)")
    manifest = json.loads(manifest_path.read_text())
    writes = changes(folder, manifest)
    if not writes:
        print("rien n'a changé")
        return
    for one in writes:
        print(f"{'création' if one['version'] == 0 else 'mise à jour'}{' prévue' if dry else ''} : {one['path']}")
    if dry:
        return
    status, _, answer = call("POST", "/batch", {"writes": [{k: v for k, v in one.items() if k != "path"}
                                                          for one in writes]})
    if status != 200:
        sys.exit(f"REFUSÉ, rien n'est écrit : {status} {answer.get('detail', answer)}")
    for one, written in zip(writes, answer["written"]):
        manifest[one["path"]] = {"version": written["version"], "body": one["body"]}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(f"{len(writes)} textes écrits")


def main() -> None:
    args = [one for one in sys.argv[1:] if one != "--dry-run"]
    if args[:1] == ["pull"] and len(args) == 3:
        pull(args[1], Path(args[2]))
    elif args[:1] == ["push"] and len(args) == 2:
        push(Path(args[1]), "--dry-run" in sys.argv)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
