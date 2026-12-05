"""A Yahoo league's fantasy playoff weeks left, read for `nba/playoffs.py`: their dates, games and each player's place.

The weeks run from the league's playoff start (or this week, once in them) to
its last; their dates are Yahoo's scoreboards, a week not drawn yet following on
from the one before (`league.week_dates`), and their games Sleeper's schedule.
Each part is enrichment: whatever will not load leaves the runs out, and the
page stands without them.
"""

import logging
from collections.abc import Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions.nba import defense
from thefrontoffice.adapters.outbound.competitions.nba import league as nba_league
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.playoffs import Placed, PlayoffWeek, runs
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.feeds import Feeds
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import PlayoffRun

logger = logging.getLogger(__name__)


def playoff_runs(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    players: Sequence[Player],
    weights: Mapping[str, float] | None,
) -> dict[str, PlayoffRun]:
    """Each of `players`' runs over the league's playoff weeks left, by key; none between seasons, in a league
    without playoffs, or where the weeks would not load."""
    current = league.current_week
    if not current or not players:
        return {}
    try:
        start = yahoo.settings().playoff_start_week
        if not start:
            return {}
        last = league.last_week(current)
        dates = nba_league.week_dates(yahoo.matchups(list(range(current, last + 1))))
        weeks = [
            PlayoffWeek(
                week,
                feeds.games.games_left(first, end) if week == current else feeds.games.games_between(first, end),
            )
            for week, (first, end) in sorted(dates.items())
            if week >= start
        ]
    except FrontOfficeError as e:
        logger.warning(f"Showing players without their playoff weeks, which would not load: {e}")
        return {}
    try:
        allowed = defense.allowed(feeds.form.box_scores(), weights)
    except FrontOfficeError as e:
        logger.warning(f"Counting playoff games without the defenses' records, which would not load: {e}")
        allowed = {}
    placed = []
    for p in players:
        profile = feeds.form.profile(p.name)
        placed.append(Placed(p.player_key, p.team, profile.position if profile else ""))
    return runs(weeks, placed, allowed)
