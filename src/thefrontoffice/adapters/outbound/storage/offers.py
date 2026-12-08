"""The trade offers seen waiting in each league, and what became of them, on disk (`competitions/perceived.OfferLog`).

Beside the day's ranks, since like them it is the app's own record: a platform lists an offer only while it waits,
so one turned down or let expire is known only by having been seen. One entry per league, kept a year.
"""

from collections.abc import Sequence
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.perceived import Offered

KEEP_FOR = timedelta(days=365)
"""A season and the one after it."""

PREFIX = "offers:"

ONCE_REFUSED = {"refused": "unknown"}
"""Statuses kept before an offer gone was told apart by how it went: each as what it then meant."""


class DiskOfferLog:
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def offers(self, league_id: str) -> list[Offered]:
        stored = self._cache.get(f"{PREFIX}{league_id}", KEEP_FOR)
        found = []
        for entry in stored if isinstance(stored, list) else []:
            match entry:
                case {
                    "key": str(key),
                    "gives": list(gives),
                    "asks": list(asks),
                    "teams": [str(offering), str(offered)],
                    "day": str(day),
                    "status": str(status),
                }:
                    last = entry.get("last_seen")
                    found.append(
                        Offered(
                            key=key,
                            sides=(tuple(str(p) for p in gives), tuple(str(p) for p in asks)),
                            teams=(offering, offered),
                            day=date.fromisoformat(day),
                            status=ONCE_REFUSED.get(status, status),
                            last_seen=date.fromisoformat(last) if isinstance(last, str) else None,
                            stage=str(entry.get("stage") or ""),
                        )
                    )
        return found

    def keep(self, league_id: str, offers: Sequence[Offered]) -> None:
        self._cache.set(
            f"{PREFIX}{league_id}",
            [
                {
                    "key": offer.key,
                    "gives": list(offer.sides[0]),
                    "asks": list(offer.sides[1]),
                    "teams": list(offer.teams),
                    "day": offer.day.isoformat(),
                    "status": offer.status,
                    "last_seen": offer.last_seen.isoformat() if offer.last_seen else None,
                    "stage": offer.stage,
                }
                for offer in offers
            ],
        )
