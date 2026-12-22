"""La commande pull/push des fiches contre un vrai serveur HTTP."""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from conftest import quoted, seat, serve, text

SCRIPT = Path(__file__).parent.parent / "scripts" / "fiches.py"


def fiches(url, token, *args, role="jardin coo"):
    environment = {**os.environ, "YAH_URL": url, "YAH_TOKEN": token, "YAH_SESSION": str(uuid.uuid4()),
                   "YAH_ROLE": role, "CF_ACCESS_CLIENT_ID": "x", "CF_ACCESS_CLIENT_SECRET": "y"}
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], env=environment,
                          capture_output=True, text=True)


def seed(portable):
    seat(portable, "jardin", "jardin données", boss="jardin coo")
    seat(portable, "_", "maman")
    for role in ("jardin coo", "jardin données", "maman"):
        assert text(portable, f"/actors/{quoted(role)}/card", f"# {role}\nsur machine-a").status_code == 200
    assert text(portable, "/projects/jardin/brief", "Le but, sur machine-a").status_code == 200


def test_pull_edit_push_in_one_batch(app_database, machines, tmp_path):
    server, url = serve(app_database)
    try:
        portable = machines["portable"]
        seed(portable)
        seat(portable, "jardin", "jardin neuf", boss="jardin coo")
        folder = tmp_path / "tire"
        pulled = fiches(url, portable.token, "pull", "tout", folder)
        assert pulled.returncode == 0, pulled.stderr
        assert (folder / "jardin" / "roles" / "jardin données.md").read_text() == "# jardin données\nsur machine-a"
        assert (folder / "_" / "roles" / "maman.md").exists() and (folder / "jardin" / "brief.md").exists()
        for path in folder.rglob("*.md"):
            path.write_text(path.read_text().replace("machine-a", "serveur"))
        (folder / "jardin" / "roles" / "jardin neuf.md").write_text("# jardin neuf")
        dry = fiches(url, portable.token, "push", folder, "--dry-run")
        assert "création prévue : jardin/roles/jardin neuf.md" in dry.stdout
        assert portable.call("GET", "/actors/maman/card").json()["version"] == 1
        pushed = fiches(url, portable.token, "push", folder)
        assert pushed.returncode == 0, pushed.stderr
        assert "5 textes écrits" in pushed.stdout
        assert portable.call("GET", "/actors/maman/card").json()["body"] == "# maman\nsur serveur"
        assert portable.call("GET", "/actors/jardin%20neuf/card").json()["version"] == 1
        assert fiches(url, portable.token, "push", folder).stdout.strip() == "rien n'a changé"
        manifest = json.loads((folder / ".yah.json").read_text())
        assert manifest["jardin/roles/jardin coo.md"]["version"] == 2
    finally:
        server.should_exit = True


def test_a_conflict_refuses_the_whole_push(app_database, machines, tmp_path):
    server, url = serve(app_database)
    try:
        portable, vps = machines["portable"], machines["serveur"]
        seed(portable)
        folder = tmp_path / "jardin"
        assert fiches(url, portable.token, "pull", "jardin", folder).returncode == 0
        assert not (folder / "_").exists()
        assert text(vps, "/actors/jardin%20coo/card", "# jardin coo\nchangé ailleurs", 1).status_code == 200
        for path in (folder / "jardin" / "roles").glob("*.md"):
            path.write_text(path.read_text() + "\nretouche")
        refused = fiches(url, portable.token, "push", folder)
        assert refused.returncode == 1 and "REFUSÉ, rien n'est écrit : 412" in refused.stderr
        assert portable.call("GET", "/actors/jardin%20donn%C3%A9es/card").json()["version"] == 1
        assert fiches(url, portable.token, "pull", "jardin", folder).returncode == 1  # dossier non vide
    finally:
        server.should_exit = True
