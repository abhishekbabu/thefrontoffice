"""The regular season played, as Yahoo's scoreboards and your daily lineups hold it: what luck is read from.

Every team's weeks come from the scoreboards already read for the season's
table: each side's fantasy points, or its total in every category. Your lineups
come from your roster as slotted on each day played, each player with that
day's line (`YahooSource.day_rosters`), against the best lineup the same players
allowed (`day.lineup_period`). A league whose lineups are set for the week, or
that scores only a player's best game, has no day to judge, so no lineups.

The same days read who you rostered was out hurt (`absences.out_hurt`), and
your week re-scored had each played his usual game — Yahoo's season average —
in the place of whoever started instead (`absences.healthy`).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.competitions.nba import absences
from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import lineup as nba_lineup
from thefrontoffice.adapters.outbound.competitions.nba import worth as nba_worth
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import amount, printed_line
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    MatchupSide,
    Pairing,
    StatCategory,
    YahooLeague,
)
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import MissedGames, PlayedWeek, ScoredCategory, SeasonResults, TeamScore

logger = logging.getLogger(__name__)

Minutes = Callable[[Sequence[Player], date], Mapping[str, float]]
"""Who played how long on a day played, by Yahoo's key: what tells a game sat out from a blank line."""

OutHurt = Callable[[Sequence[Player], date, Mapping[str, float]], set[str]]
"""Who of a day's roster was out hurt for a game his club played, by Yahoo's key, given each one's minutes that day
(`absences.out_hurt`). Raises `PlatformError` where the day's games would not load."""


@dataclass(frozen=True)
class _Day:
    """One day of yours played: your roster as slotted on it, the minutes each played, and its best lineup."""

    on: date
    roster: Sequence[Player]
    minutes: Mapping[str, float]
    best: nba_day.AgainstBest


def season_results(
    yahoo: YahooSource, league: YahooLeague, today: date, minutes: Minutes, hurt: OutHurt
) -> SeasonResults:
    """Every regular-season week settled before the one being played, your lineups on each of its days, and who
    you rostered was out hurt on them.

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
    slots = nba_lineup.slots(rules.slots)
    daily = bool(slots) and not rules.weekly_lineups and not rules.best_game
    days = _days(yahoo, mine, settled, slots, league.by_points, today, minutes) if daily else None
    injured = _injuries(yahoo, days, slots, league.by_points, rules.categories, hurt) if days is not None else None
    swaps, missed = injured if injured is not None else ({}, None)

    def best(week: int, pairings: Sequence[Pairing]) -> TeamScore | None:
        if not days or not categories:
            return None
        return _rescored(mine, pairings, [day.best for day in days.get(week, ())], rules.categories, by_points=False)

    def healthy(week: int, pairings: Sequence[Pairing]) -> TeamScore | None:
        if injured is None:
            return None
        return _rescored(mine, pairings, swaps.get(week, []), rules.categories, league.by_points)

    scored = tuple(
        PlayedWeek(
            week=week,
            scores=tuple(s for p in pairings for s in _scores(p, categories, league.by_points)),
            best=best(week, pairings),
            healthy=healthy(week, pairings),
        )
        for week, pairings in settled.items()
    )
    return SeasonResults(
        mine=mine,
        names=names,
        weeks=scored,
        categories=categories,
        lineups=tuple(day.best.period for week in days.values() for day in week) if days is not None else None,
        unit="pts" if league.by_points else "starts",
        missed=missed,
    )


def _rescored(
    mine: str,
    pairings: Sequence[Pairing],
    days: Sequence[nba_day.AgainstBest],
    scored: Sequence[StatCategory],
    by_points: bool,
) -> TeamScore | None:
    """Your week re-scored with each of `days`' lineups: your points plus what they add over yours, or each
    category's total with their swaps (`day.rescored`), your week as it stands where none swaps anybody. None
    where you played nobody that week."""
    found = next((p for p in pairings if mine in (p.mine.team_key, p.opponent.team_key)), None)
    if found is None:
        return None
    side, other = (found.mine, found.opponent) if found.mine.team_key == mine else (found.opponent, found.mine)
    if by_points:
        gained = sum(day.period.best - day.period.scored for day in days)
        return TeamScore(team_id=mine, opponent=other.team_key, points=amount(side.points) + gained)
    if not any(day.added or day.dropped for day in days):
        as_is = tuple(ScoredCategory(name=c.name, made=c.stat_id, fewer_wins=c.fewer_wins) for c in scored)
        return _score(side, other.team_key, as_is, by_points=False)
    return TeamScore(team_id=mine, opponent=other.team_key, categories=nba_day.rescored(side.stats, days, scored))


def _injuries(
    yahoo: YahooSource,
    days: Mapping[int, Sequence[_Day]],
    slots: Sequence[str],
    by_points: bool,
    scored: Sequence[StatCategory],
    hurt: OutHurt,
) -> tuple[dict[int, list[nba_day.AgainstBest]], tuple[MissedGames, ...]] | None:
    """Each day had nobody been out hurt (`absences.healthy`), by week, and who was out, by week and player: each
    at his season's average, one with none this season counted out but valued at nothing. None where a day's games
    or the averages would not load, since a season missing an injury would read as healthier than it was."""
    try:
        out = {(week, day.on): hurt(day.roster, day.on, day.minutes) for week, held in days.items() for day in held}
        keys = sorted({key for gone in out.values() for key in gone})
        usual = yahoo.averages(keys, (Average.SEASON,)).get(Average.SEASON, {}) if keys else {}
    except FrontOfficeError as e:
        logger.warning(f"Reading the season without who was out hurt, it would not load: {e}")
        return None
    lines = [*(p for held in days.values() for day in held for p in day.roster if nba_day.played(p)), *usual.values()]
    value = _value(lines, by_points, scored)
    swaps: dict[int, list[nba_day.AgainstBest]] = {}
    rows: dict[tuple[int, str], MissedGames] = {}
    for week, held in days.items():
        for day in held:
            gone = out[(week, day.on)]
            valued = {key: usual[key] for key in gone if key in usual}
            found = absences.healthy(week, day.on, day.roster, valued, slots, value, day.minutes)
            swaps.setdefault(week, []).append(found)
            gains = {row.player_id: row.lost for row in found.period.benched}
            for player in (p for p in day.roster if p.player_key in gone):
                kept = rows.get((week, player.player_key))
                rows[(week, player.player_key)] = MissedGames(
                    week=week,
                    player_id=player.player_key,
                    player=player.name,
                    missed=(kept.missed if kept else 0) + 1,
                    started=(kept.started if kept else 0) + (player.player_key in gains),
                    lost=round(
                        (kept.lost if kept else 0.0) + (gains.get(player.player_key, 0.0) if by_points else 0.0), 2
                    ),
                )
    return swaps, tuple(rows.values())


def _value(lines: Sequence[nba_day.Counted], by_points: bool, scored: Sequence[StatCategory]) -> absences.Value:
    """What a game of a line adds started: its fantasy points, or its worth across the league's categories scaled
    over `lines` — every game your players played, and the usual ones of those out (`worth.category_value`)."""
    if by_points:
        return lambda line: amount(line.points)
    worth = nba_worth.category_value(scored, [printed_line(line.stats) for line in lines])
    return lambda line: worth(printed_line(line.stats)) or 0.0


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


def _days(
    yahoo: YahooSource,
    mine: str,
    settled: Mapping[int, Sequence[Pairing]],
    slots: Sequence[str],
    by_points: bool,
    today: date,
    minutes: Minutes,
) -> dict[int, list[_Day]] | None:
    """Your lineup on every day of every week settled against the best one, by week; None where any day would not
    load, since a season missing days would read as better set than it was."""
    periods: dict[int, list[_Day]] = {}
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
                took = minutes(roster, on)
                best = nba_day.lineup_period(week, on, roster, slots, by_points, took)
                periods.setdefault(week, []).append(_Day(on=on, roster=roster, minutes=took, best=best))
    except FrontOfficeError as e:
        logger.warning(f"Reading the season without your lineups, a day of them would not load: {e}")
        return None
    return periods
