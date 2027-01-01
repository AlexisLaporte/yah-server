"""Combien d'essais une adresse a-t-elle : comptés en mémoire, sur une fenêtre glissante."""
import ipaddress
import threading
import time

from fastapi import HTTPException


class Tries:
    """`most` essais par `seconds` et par adresse ; `around`, pour le bloc IPv6 plus large qui la contient."""

    def __init__(self, most: int, around: int, seconds: float):
        self.most, self.around, self.seconds = most, around, seconds
        self.seen: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def count(self, address: str) -> None:
        """Vérifier et noter l'essai en un seul geste : des essais simultanés comptent chacun. 429 au-delà. Un inconnu qui insiste
        ne bloque que son adresse."""
        limits = networks(address, self.most, self.around)
        with self.lock:
            now = time.monotonic()
            for one in list(self.seen):
                self.seen[one] = [at for at in self.seen[one] if now - at < self.seconds]
                if not self.seen[one]:
                    del self.seen[one]
            if any(len(self.seen.get(who, ())) >= most for who, most in limits.items()):
                raise HTTPException(429, "trop d'essais : attendre une minute")
            for who in limits:
                self.seen.setdefault(who, []).append(now)


    def forgive(self, address: str) -> None:
        """Un essai compté d'avance, et réussi."""
        with self.lock:
            for who in networks(address, self.most, self.around):
                if self.seen.get(who):
                    self.seen[who].pop()


def networks(address: str, most: int, around: int) -> dict[str, int]:
    """Les réseaux qui comptent cet essai, et leur limite. Un abonné IPv6 tient tout un /64, souvent un /48 : ce sont eux
    qu'on compte, pas chacune de leurs adresses."""
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return {address: most}
    if found.version == 4:
        return {address: most}
    return {str(ipaddress.ip_network((found, size), strict=False)): limit for size, limit in ((64, most), (48, around))}


def network(address: str) -> str:
    """Le réseau d'où l'on parle : l'adresse IPv4, ou le /64 IPv6."""
    return next(iter(networks(address, 0, 0)))
