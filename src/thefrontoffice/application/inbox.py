"""What needs the manager now, across every league: one list, soonest lock first.

Each league's to-do list is read as its own week page reads it — ranked by
the forecast, carrying the last verdict, marked with the manager's decisions
— and only what is due this week and not hidden is kept. The leagues are
read at once, because each is a platform's round trip and nobody waits for
the slowest one twice; and each fails alone, because one platform being down
says nothing about what the others need.
"""

import logging
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import Action, InboxItem, inbox_order, pressing
from thefrontoffice.domain.ports import LeagueRef

logger = logging.getLogger(__name__)

MAX_PARALLEL_LEAGUES = 8
"""Leagues read at once: more than anybody plays in, fewer than would crowd a platform."""


@dataclass(frozen=True)
class InboxSource:
    """One competition's leagues, as the inbox reads them: how to list them, and each one's to-do list."""

    key: str
    """The competition's registry key."""
    leagues: Callable[[], Sequence[LeagueRef]]
    to_do: Callable[[str], Sequence[Action]]
    """One league's to-do list, by league id, as its week page marks it."""


@dataclass(frozen=True)
class LeagueFailure:
    """A league, or a whole competition, the inbox could not read, and why."""

    key: str
    error: FrontOfficeError
    league_id: str = ""
    """Empty where the competition's leagues could not even be listed."""
    league: str = ""


@dataclass(frozen=True)
class InboxView:
    """Every league's pressing items in one order, and what could not be read."""

    items: list[InboxItem] = field(default_factory=list)
    failures: list[LeagueFailure] = field(default_factory=list)


@dataclass(frozen=True)
class _League:
    source: InboxSource
    league: LeagueRef


class InboxEngine:
    """Every configured league's to-do list, merged into one."""

    def __init__(self, sources: Sequence[InboxSource]):
        self.sources = sources

    def inbox(self) -> InboxView:
        """What needs the manager now: each league's items due this week, soonest lock first, then biggest gain."""
        if not self.sources:
            return InboxView()
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_LEAGUES) as pool:
            listed = list(pool.map(_leagues, self.sources))
            failures = [found for found in listed if isinstance(found, LeagueFailure)]
            leagues = [league for found in listed if not isinstance(found, LeagueFailure) for league in found]
            read = list(pool.map(_items, leagues))
        items = [item for found in read if not isinstance(found, LeagueFailure) for item in found]
        failures += [found for found in read if isinstance(found, LeagueFailure)]
        return InboxView(items=sorted(items, key=inbox_order), failures=failures)


def _leagues(source: InboxSource) -> list[_League] | LeagueFailure:
    try:
        return [_League(source, league) for league in source.leagues()]
    except FrontOfficeError as e:
        logger.warning(f"Leaving {source.key} out of the inbox: {e}")
        return LeagueFailure(key=source.key, error=e)


def _items(found: _League) -> list[InboxItem] | LeagueFailure:
    source, league = found.source, found.league
    try:
        actions = source.to_do(league.league_id)
    except FrontOfficeError as e:
        logger.warning(f"Leaving {league.name} ({source.key}) out of the inbox: {e}")
        return LeagueFailure(key=source.key, error=e, league_id=league.league_id, league=league.name)
    return [
        InboxItem(key=source.key, league_id=league.league_id, league=league.name, action=action)
        for action in actions
        if pressing(action)
    ]
