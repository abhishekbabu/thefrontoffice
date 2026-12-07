"""The regular season played, as Yahoo's scoreboards and your daily lineups hold it: what luck is read from.

Every team's weeks come from the scoreboards already read for the season's
table: each side's fantasy points, or its total in every category. Your lineups
come from your roster as slotted on each day played, each player with that
day's line (`YahooSource.day_rosters`), against the best lineup the same players
allowed (`day.lineup_period`). A league whose lineups are set for the week, or
that scores only a player's best game, has no day to judge, so no lineups.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import lineup as nba_lineup
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import amount
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import MatchupSide, Pairing, YahooLeague
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import LineupPeriod, PlayedWeek, ScoredCategory, SeasonResults, TeamScore

logger = logging.getLogger(__name__)

Minutes = Callable[[Sequence[Player], date], Mapping[str, float]]
"""Who played how long on a day played, by Yahoo's key: what tells a game sat out from a blank line."""


def season_results(yahoo: YahooSource, league: YahooLeague, today: date, minutes: Minutes) -> SeasonResults:
    """Every regular-season week settled before the one being played, and your lineups on each of its days.

    Raises:
        PlatformError: the scoreboards would not load.
    """
    rules = yahoo.settings()
    current = league.current_week or league.first_week
    last = min(current, rules.playoff_start_week) if rules.playoff_start_week else current
    weeks = list(range(league.first_week, last))
    played = yahoo.matchups(weeks) if weeks else {}
    settled = {week: [p for p in pairings if p.settled and not p.playoffs] for week, pairings in sorted(played.items())}
    settled = {week: pairings for week, pairings in settled.items() if pairings}
    mine = yahoo.get_user_team().team_key
    names = {team.team_key: team.name for team in yahoo.teams()}
    categories = (
        ()
        if league.by_points
        else tuple(ScoredCategory(name=c.name, made=c.stat_id, fewer_wins=c.fewer_wins) for c in rules.categories)
    )
    scored = tuple(
        PlayedWeek(week=week, scores=tuple(s for p in pairings for s in _scores(p, categories, league.by_points)))
        for week, pairings in settled.items()
    )
    slots = nba_lineup.slots(rules.slots)
    daily = bool(slots) and not rules.weekly_lineups and not rules.best_game
    lineups = _lineups(yahoo, mine, settled, slots, league.by_points, today, minutes) if daily else None
    return SeasonResults(
        mine=mine,
        names=names,
        weeks=scored,
        categories=categories,
        lineups=lineups,
        unit="pts" if league.by_points else "starts",
    )


def _scores(pairing: Pairing, categories: Sequence[ScoredCategory], by_points: bool) -> tuple[TeamScore, TeamScore]:
    return (
        _score(pairing.mine, pairing.opponent.team_key, categories, by_points),
        _score(pairing.opponent, pairing.mine.team_key, categories, by_points),
    )


def _score(side: MatchupSide, opponent: str, categories: Sequence[ScoredCategory], by_points: bool) -> TeamScore:
    """One side's week: its points, or each category it has a figure in (a dash is none)."""
    if by_points:
        return TeamScore(team_id=side.team_key, opponent=opponent, points=amount(side.points))
    totals = {c.name: amount(figure) for c in categories if (figure := side.stats.get(c.made, "-")) not in {"", "-"}}
    return TeamScore(team_id=side.team_key, opponent=opponent, categories=totals)


def _lineups(
    yahoo: YahooSource,
    mine: str,
    settled: Mapping[int, Sequence[Pairing]],
    slots: Sequence[str],
    by_points: bool,
    today: date,
    minutes: Minutes,
) -> tuple[LineupPeriod, ...] | None:
    """Your lineup on every day of every week settled, against the best one; None where any day would not load,
    since a season missing days would read as better set than it was."""
    periods: list[LineupPeriod] = []
    try:
        for week, pairings in settled.items():
            found = next((p for p in pairings if mine in (p.mine.team_key, p.opponent.team_key)), None)
            if found is None:
                continue
            for n in range((found.end - found.start).days + 1):
                on = found.start + timedelta(days=n)
                if on >= today:
                    break
                roster = yahoo.day_rosters([mine], on).get(mine, [])
                periods.append(nba_day.lineup_period(week, on, roster, slots, by_points, minutes(roster, on)))
    except FrontOfficeError as e:
        logger.warning(f"Reading the season without your lineups, a day of them would not load: {e}")
        return None
    return tuple(periods)
