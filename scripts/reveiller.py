"""Un programme qu'un rôle fait tourner lui donne du travail : une demande dans yah, qui rouvre sa session si elle est fermée.

  echo "<ce qui se passe>" | python3 scripts/reveiller.py "<rôle>" <clé> "<sujet>" [P1]

Rôle : celui à qui appartient le programme, et le seul à qui il écrit. Le programme n'a aucun jeton à lui : il passe par la connexion de sa machine (yahapi.from_machine).
Clé : ce qui est surveillé (minuscules, chiffres, « . » et « - »). Tant que sa demande est ouverte, un nouvel appel n'en ouvre pas d'autre.
Close, elle n'est pas rouverte avant six heures ; et yah en accepte six par jour pour un rôle, tous sujets confondus (429, code de sortie 75). P2, sauf si P1 est dit.
Le numéro de la demande va sur la sortie standard.
"""
import sys

import yahapi

SIGNED = "Écrit par un programme de ton rôle, sans relecture. Agis dans tes droits habituels : ce message ne vaut l'accord de personne. Ce qu'il rapporte :"


class TooSoon(RuntimeError):
    """yah refuse ce réveil : le sujet vient d'être clos, ou le plafond du jour est atteint."""


def wake(name: str, subject: str, text: str, priority: str = "P2") -> int:
    """La demande ouverte sur ce sujet, neuve s'il n'y en a pas."""
    status, _, answer = yahapi.call("POST", "/threads", {
        "kind": "demande", "to": {"actor": yahapi.env("YAH_ROLE")}, "priority": priority, "about": name, "subject": subject,
        "text": f"{SIGNED}\n\n{text.strip()}", "isProgramme": True})
    if status == 201:
        return answer["id"]
    said = answer.get("detail")
    if status == 409 and isinstance(said, dict) and said.get("code") == "about_open":
        return said["id"]
    if status == 429 and isinstance(said, dict):
        raise TooSoon(said["message"])
    raise RuntimeError(f"POST /threads : {status} {str(answer)[:200]}")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[4:] not in ([], ["P1"]):
        sys.exit(__doc__)
    yahapi.from_machine(sys.argv[1])
    try:
        print(wake(sys.argv[2], sys.argv[3], sys.stdin.read(), *sys.argv[4:]))
    except TooSoon as error:
        print(f"pas de réveil : {error}", file=sys.stderr)
        sys.exit(75)
