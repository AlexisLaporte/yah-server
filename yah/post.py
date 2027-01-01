"""Le récapitulatif par e-mail, dans le service en ligne (host.py) : au plus un par heure et par personne, et aucun quand rien ne l'attend. Ce qu'il dit
est dans digest.py ; à qui, et jusqu'où elle a été prévenue, dans commons/mailings.py. Éteint tant que ces réglages manquent ; les cinq vont ensemble.

YAH_MAIL_KEY      la clé de l'API d'envoi (Scaleway, Transactional Email)
YAH_MAIL_PROJECT  son projet
YAH_MAIL_REGION   sa région (fr-par)
YAH_MAIL_FROM     l'adresse d'envoi, d'un domaine vérifié là-bas
YAH_MAIL_TO       les comptes qui en reçoivent, par leur numéro, séparés par des virgules : aucun autre, et yah ne garde l'adresse d'aucun autre
"""
import logging
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

import requests

from . import delivery, digest, forms, humans, members, settings, ui_groups
from .commons import links, mailings
from .digest import Letter, Line
from .forms import Inside

PERIOD_S = 60
NAMES = ("YAH_MAIL_KEY", "YAH_MAIL_PROJECT", "YAH_MAIL_REGION", "YAH_MAIL_FROM", "YAH_MAIL_TO")
ADDRESS = re.compile(r"[^\s@<>\",;:\\]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}")

log = logging.getLogger("yah.post")


@dataclass(frozen=True)
class Mailer:
    key: str = field(repr=False)
    project: str
    region: str
    sender: str
    accounts: frozenset[int]
    transport: Callable = field(default=requests.post, repr=False)

    def send(self, address: str, letter: Letter) -> bool:
        """Sans redirection : la clé ne va qu'à cette adresse. Un refus se dit au journal par son code, jamais avec l'adresse de la personne."""
        body = {"from": {"email": self.sender, "name": "yah"}, "to": [{"email": address}], "subject": letter.subject, "text": letter.text, "html": letter.html,
                "project_id": self.project, "additional_headers": [{"key": "List-Unsubscribe", "value": f"<{settings.origin()}/compte>"}]}
        try:
            answer = self.transport(f"https://api.scaleway.com/transactional-email/v1alpha1/regions/{self.region}/emails",
                                    json=body, headers={"X-Auth-Token": self.key}, timeout=10, allow_redirects=False)
        except requests.RequestException as error:
            log.warning("e-mail non parti : %s", type(error).__name__)
            return False
        if answer.status_code not in (200, 201):
            log.warning("e-mail refusé par le service d'envoi : %s", answer.status_code)
            return False
        return True


def from_env() -> Mailer | None:
    given = {name: os.environ.get(name, "") for name in NAMES}
    if not any(given.values()):
        return None
    if missing := [name for name, value in given.items() if not value]:
        raise RuntimeError(f"e-mails réglés à moitié, il manque : {', '.join(missing)} (yah/post.py les décrit)")
    accounts = given["YAH_MAIL_TO"].split(",")
    if not all(one.isascii() and one.isdigit() for one in accounts) or not ADDRESS.fullmatch(given["YAH_MAIL_FROM"]) or not re.fullmatch(r"[a-z]{2}-[a-z]{3}", given["YAH_MAIL_REGION"]):
        raise RuntimeError("YAH_MAIL_TO : des numéros de compte séparés par des virgules ; YAH_MAIL_FROM : une adresse ; YAH_MAIL_REGION : fr-par")
    return Mailer(given["YAH_MAIL_KEY"], given["YAH_MAIL_PROJECT"], given["YAH_MAIL_REGION"], given["YAH_MAIL_FROM"], frozenset(map(int, accounts)))


class Rounds(threading.Thread):
    """Un passage par minute : chaque compte y a son tour une fois par heure d'horloge."""

    def __init__(self, mailer: Mailer, pool, inside: Inside):
        super().__init__(name="yah-post", daemon=True)
        self.mailer, self.pool, self.inside = mailer, pool, inside
        self.stopped = threading.Event()

    def run(self) -> None:
        while not self.stopped.wait(PERIOD_S):
            self.tick()

    def stop(self) -> None:
        self.stopped.set()
        self.join()

    def tick(self) -> int:
        """Rend le nombre d'e-mails partis. Un compte en panne n'arrête pas les autres ; il est repris à l'heure suivante."""
        sent = 0
        for account in sorted(self.mailer.accounts):
            try:
                sent += self.serve(account)
            except Exception as error:
                log.error("récapitulatif raté pour le compte %s : %s", account, type(error).__name__)
        return sent

    def serve(self, account: int) -> bool:
        with self.pool.connection() as conn:
            address = mailings.take_hour(conn, account)
            if address is None:
                return False
            known, people = mailings.marks(conn, account), links.people(conn, account)
        lines, fresh, reached = self.gather(account, known, people)
        # Un espace qu'elle ne connaissait pas part d'aujourd'hui, même si l'envoi échoue ; le reste n'avance qu'une fois l'e-mail parti.
        is_done = not lines or self.mailer.send(address, digest.letter(lines))
        with self.pool.connection() as conn, conn.transaction():
            mailings.advance(conn, account, {**fresh, **(reached if is_done else {})})
        return bool(lines) and is_done

    def gather(self, account: int, known: dict[tuple[int, str], int], people: list[dict]) -> tuple[list[Line], dict, dict]:
        """Les lignes, les repères de départ des espaces neufs, et ceux à poser une fois l'e-mail parti."""
        lines: list[Line] = []
        fresh: dict[tuple[int, str], int] = {}
        reached: dict[tuple[int, str], int] = {}

        def look(conn, owner: int, group: str, read: Callable[[int, int], list[Line]]) -> None:
            if (owner, group) not in known:
                fresh[owner, group] = digest.newest(conn)
                return
            upto = digest.newest(conn, settled=True)
            lines.extend(read(known[owner, group], upto))
            reached[owner, group] = upto
        if self.inside.of(account):
            with self.inside.opened(account) as conn:
                if not is_paused(conn):
                    look(conn, account, "", lambda after, upto: digest.news(conn, after, upto))
        for one in self.inside.further(account):
            with forms.reading(one) as conn:
                if not is_paused(conn):
                    # Aucun groupe ne porte une barre : ce repère n'est celui d'aucun autre.
                    look(conn, account, one.space.prefix, lambda after, upto: digest.news(conn, after, upto))
        for one in people if settings.has_humans() else []:
            if not self.inside.of(one["id"]):
                continue
            with self.inside.opened(one["id"]) as conn:
                for member in [*members.of(conn, account, one["link"]), *members.alone(conn, account, one["link"])] if not is_paused(conn) else []:
                    look(conn, one["id"], mark_of(member), lambda after, upto, me=member: humans.news(conn, me, after, upto, one["name"], ui_groups.link_of(one["id"], me)))
        return lines, fresh, reached


def mark_of(member: members.Member) -> str:
    """Où en est cette lecture : par groupe, ou par tâche ouverte seule, qu'aucun nom de groupe ne peut porter."""
    return member.group if member.task is None else f"/{member.task}"


def is_paused(conn) -> bool:
    return delivery.load(conn)["paused_at"] is not None
