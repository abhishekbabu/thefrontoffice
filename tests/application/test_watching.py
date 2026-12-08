"""Tests for looking at trade offers in the background: `application/watching.py`."""

import logging
from datetime import timedelta

from support.logs import capture_logs

from thefrontoffice.application import watching
from thefrontoffice.application.watching import OfferWatch, WatchedLeagues
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.ports import LeagueRef

EVERY = timedelta(hours=2)


def _source(
    key: str, waiting: dict[str, int], watched: list[str], down: frozenset[str] = frozenset()
) -> WatchedLeagues:
    def watch(league_id: str) -> int:
        watched.append(league_id)
        if league_id in down:
            raise PlatformError(f"{league_id} is down")
        return waiting[league_id]

    return WatchedLeagues(
        key=key, leagues=lambda: [LeagueRef(league_id=league, name=league) for league in waiting], watch=watch
    )


def test_every_watched_league_is_looked_at_and_the_offers_still_waiting_are_counted() -> None:
    watched: list[str] = []
    watch = OfferWatch(lambda: [_source("nba-yahoo", {"l.1": 2, "l.2": 1}, watched)], every=EVERY)

    assert watch.every == EVERY
    assert watch.sync() == 3 and watched == ["l.1", "l.2"]


def test_asked_for_one_league_only_that_one_is_looked_at() -> None:
    watched: list[str] = []
    watch = OfferWatch(lambda: [_source("nba-yahoo", {"l.1": 2, "l.2": 1}, watched)], every=EVERY)

    assert watch.sync(["l.2"]) == 1 and watched == ["l.2"]


def test_a_league_or_competition_that_will_not_load_is_left_to_the_next_round_and_said() -> None:
    watched: list[str] = []

    def unlisted() -> list[LeagueRef]:
        raise PlatformError("Yahoo is down")

    broken = WatchedLeagues(key="nfl-sleeper", leagues=unlisted, watch=lambda _: 0)
    flaky = _source("nba-yahoo", {"l.1": 2, "l.2": 1}, watched, down=frozenset({"l.1"}))

    with capture_logs(watching.__name__, logging.WARNING) as logs:
        waiting = OfferWatch(lambda: [broken, flaky], every=EVERY).sync()

    assert waiting == 1 and watched == ["l.1", "l.2"]
    assert len(logs.at(logging.WARNING)) == 2
