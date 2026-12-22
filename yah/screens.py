"""La copie de l'écran d'une session, le temps que la personne la regarde.

Rien n'est gardé : tout vit en mémoire, et s'efface dès que la page n'est plus ouverte. La page dit quelle
session elle regarde ; la machine de cette session le lit, envoie le texte de son écran, et yah refuse
celui d'une session que personne ne regarde. Lecture seule : rien ne va de la page vers le terminal.
"""
import re
import threading
import time
from dataclasses import dataclass

# Sans nouvelle de la page pendant ce temps, elle est tenue pour fermée.
WATCH_S = 20.0
MASK = "•••"
# Les secrets dont la forme se reconnaît. Un filet, pas une garantie : une valeur sans forme propre, ou
# coupée par le bord de l'écran, passe.
SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?"
    r"|\b(?:sk-|sk_live_|rk_live_|yah_|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|glpat-|xox[abeprs]-|ops_|SCW|AKIA|AIza)[\w-]{12,}"
    r"|(?i:(?<=bearer )[\w.~+/=-]{12,})", re.DOTALL)


NAMED = re.compile(r"""(://[^\s:/@]+:|(?i:password|passwd|secret|token|api_?key)["']?\s*[=:]\s*["']?)[^\s"'@]{8,}""")


def masked(text: str) -> str:
    return NAMED.sub(rf"\1{MASK}", SECRETS.sub(MASK, text))


@dataclass
class Screen:
    machine: str
    seen: float
    text: str | None = None
    at_ms: int | None = None


class Screens:
    def __init__(self, clock=time.monotonic):
        self.clock, self.lock = clock, threading.Lock()
        self.kept: dict[str, Screen] = {}

    def _sweep(self) -> None:
        limit = self.clock() - WATCH_S
        self.kept = {sid: one for sid, one in self.kept.items() if one.seen > limit}

    def watch(self, sid: str, machine: str) -> Screen:
        """La page regarde cette session : sa dernière copie, si la machine en a envoyé une."""
        with self.lock:
            self._sweep()
            known = self.kept.get(sid)
            if known is None or known.machine != machine:
                known = self.kept[sid] = Screen(machine, self.clock())
            known.seen = self.clock()
            return Screen(known.machine, known.seen, known.text, known.at_ms)

    def watched(self, machine: str) -> list[str]:
        with self.lock:
            self._sweep()
            return sorted(sid for sid, one in self.kept.items() if one.machine == machine)

    def put(self, sid: str, machine: str, text: str) -> bool:
        """Faux si personne ne regarde plus cette session de cette machine : le texte n'est pas pris."""
        with self.lock:
            self._sweep()
            known = self.kept.get(sid)
            if known is None or known.machine != machine:
                return False
            known.text, known.at_ms = masked(text), int(time.time() * 1000)
            return True
