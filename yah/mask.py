"""Les secrets qu'une copie ne montre pas (direct.py) : un filet, pas une garantie.

Chaque longueur suivie d'une condition est bornée : un texte fait pour cela bloquerait sinon le service."""
import re

MASK = "•••"
# Ceux dont la forme se reconnaît.
SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\beyJ[\w-]{8,1000}\.[\w-]{8,}(?:\.[\w-]*)?"
    r"|\b(?:sk-|sk_live_|rk_live_|yah_|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|glpat-|xox[abeprs]-|ops_|whsec_|npm_|GOCSPX-|ya29\.|SCW|AKIA|AIza)[\w-]{12,}"
    r"|\bre_[A-Za-z0-9]{8}_[\w-]{12,}|\bSG\.[\w-]{16,}\.[\w-]{16,}"
    r"|(?i:(?<=bearer )[\w.~+/=-]{12,})", re.DOTALL)
# Ceux que seul leur nom trahit : le mot de passe d'une adresse, et la valeur d'un nom comme SCW_SECRET_KEY.
NAMED = re.compile(
    r"""(://[^\s:/@]*:)[^\s"'@]{4,200}(?=@)"""
    r"""|((?i:(?:passw(?:or)?d|mot de passe|secret|token|(?:api|access|private)[_-]?key)[\w-]{0,40})["']?\s*[=:]\s*["']?)[^\s"']{8,}""")


def masked(text: str) -> str:
    return NAMED.sub(lambda found: (found[1] or found[2]) + MASK, SECRETS.sub(MASK, text))
