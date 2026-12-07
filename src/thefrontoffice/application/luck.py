"""Luck and lineup efficiency over the season played: all-play, expected wins, and what the bench held.

Whatever the sport: a week won on points compares points, one won on
categories compares the categories each side wins. Every team is played
against every other each week for its all-play record, and the share of those
it wins is what a week against one opponent was worth in expectation.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Literal

from thefrontoffice.domain.models import (
    BenchedStart,
    Fortune,
    LineupEfficiency,
    LineupPeriod,
    PlayedWeek,
    ScoredCategory,
    SeasonLuck,
    SeasonResults,
    TeamLuck,
    TeamScore,
    WinLoss,
)
from thefrontoffice.domain.ports import SeasonResultsProvider

LUCKY = 0.5
"""The wins over or under expectation at which a season reads as lucky or unlucky: half a week's result."""

Result = Literal["win", "loss", "tie"]


def result(mine: TeamScore, theirs: TeamScore, categories: Sequence[ScoredCategory]) -> Result | None:
    """How `mine` fared against `theirs` in the same week: on points, or on the categories each won where
    `categories` names them. None where the two have nothing to compare."""
    if not categories:
        if mine.points is None or theirs.points is None:
            return None
        return _compare(mine.points, theirs.points)
    won = lost = 0
    for category in categories:
        a, b = mine.categories.get(category.name), theirs.categories.get(category.name)
        if a is None or b is None or a == b:
            continue
        if (a < b) == category.fewer_wins:
            won += 1
        else:
            lost += 1
    compared = any(c.name in mine.categories and c.name in theirs.categories for c in categories)
    return _compare(won, lost) if compared else None


def _compare(a: float, b: float) -> Result:
    return "win" if a > b else "loss" if a < b else "tie"


def _add(record: WinLoss, outcome: Result) -> WinLoss:
    return record.model_copy(
        update={
            "wins": record.wins + (outcome == "win"),
            "losses": record.losses + (outcome == "loss"),
            "ties": record.ties + (outcome == "tie"),
        }
    )


def _wins(record: WinLoss) -> float:
    return record.wins + record.ties / 2


def all_play(week: PlayedWeek, categories: Sequence[ScoredCategory]) -> dict[str, WinLoss]:
    """Each team's record in `week` had it played every other team that week."""
    found: dict[str, WinLoss] = {}
    for mine in week.scores:
        record = WinLoss()
        for theirs in week.scores:
            if theirs.team_id != mine.team_id and (outcome := result(mine, theirs, categories)) is not None:
                record = _add(record, outcome)
        found[mine.team_id] = record
    return found


def season_luck(results: SeasonResults) -> SeasonLuck:
    """Every team's record, all-play record and luck over the weeks played, and your lineups against the best.

    A team's expected wins count only the weeks it played somebody: each is worth
    its all-play share that week. Its luck is its wins over them, a tie half one.
    """
    records: dict[str, WinLoss] = {}
    plays: dict[str, WinLoss] = defaultdict(WinLoss)
    expected: dict[str, float] = defaultdict(float)
    for week in results.weeks:
        everyone = all_play(week, results.categories)
        by_id = {score.team_id: score for score in week.scores}
        for score in week.scores:
            weekly = everyone[score.team_id]
            plays[score.team_id] = plays[score.team_id].model_copy(
                update={
                    "wins": plays[score.team_id].wins + weekly.wins,
                    "losses": plays[score.team_id].losses + weekly.losses,
                    "ties": plays[score.team_id].ties + weekly.ties,
                }
            )
            opponent = by_id.get(score.opponent)
            outcome = result(score, opponent, results.categories) if opponent is not None else None
            if outcome is None:
                continue
            records[score.team_id] = _add(records.get(score.team_id, WinLoss()), outcome)
            games = weekly.wins + weekly.losses + weekly.ties
            expected[score.team_id] += _wins(weekly) / games if games else 0.5
    teams = [
        _team(team_id, results, plays.get(team_id, WinLoss()), records.get(team_id), expected.get(team_id))
        for team_id in results.names
    ]
    teams.sort(key=lambda t: (t.luck is None, -(t.luck or 0.0), t.name.lower()))
    mine = next((t for t in teams if t.mine), None)
    return SeasonLuck(
        weeks=len(results.weeks),
        through=max((w.week for w in results.weeks), default=None),
        fortune=fortune(mine.luck) if mine is not None and mine.luck is not None else None,
        teams=teams,
        lineup=efficiency(results.lineups, results.unit) if results.lineups is not None else None,
        benched=benched(results.lineups or ()),
    )


def _team(
    team_id: str, results: SeasonResults, plays: WinLoss, record: WinLoss | None, expected: float | None
) -> TeamLuck:
    luck = round(_wins(record) - (expected or 0.0), 2) if record is not None else None
    return TeamLuck(
        team_id=team_id,
        name=results.names[team_id],
        mine=team_id == results.mine,
        record=record,
        all_play=plays,
        expected_wins=round(expected, 2) if record is not None and expected is not None else None,
        luck=luck,
    )


def fortune(luck: float) -> Fortune:
    """What wins over expectation add up to: lucky or unlucky past half a week's result (`LUCKY`), else even."""
    return "lucky" if luck >= LUCKY else "unlucky" if luck <= -LUCKY else "even"


def efficiency(periods: Iterable[LineupPeriod], unit: Literal["starts", "pts"]) -> LineupEfficiency:
    """Your lineups' total against the best ones' over every period played."""
    listed = list(periods)
    scored = round(sum(p.scored for p in listed), 2)
    best = round(sum(p.best for p in listed), 2)
    return LineupEfficiency(unit=unit, scored=scored, best=best, share=round(scored / best, 4) if best > 0 else None)


def benched(periods: Iterable[LineupPeriod]) -> list[BenchedStart]:
    """What the bench held, one row per week and player — his nights summed — the most first."""
    rows: dict[tuple[int, str], BenchedStart] = {}
    for period in periods:
        for row in period.benched:
            key = (row.week, row.player_id)
            held = rows.get(key)
            rows[key] = (
                row
                if held is None
                else held.model_copy(
                    update={"lost": round(held.lost + row.lost, 2), "times": held.times + row.times, "day": None}
                )
            )
    return sorted(rows.values(), key=lambda r: (-r.lost, -r.week, r.player.lower()))


class LuckEngine:
    """Luck and lineup efficiency, for a competition that reads its season played."""

    def __init__(self, provider: SeasonResultsProvider) -> None:
        self.provider = provider

    def luck(self, league_id: str) -> SeasonLuck:
        """The season played so far, read for luck and lineups (`season_luck`)."""
        return season_luck(self.provider.season_results(league_id))
