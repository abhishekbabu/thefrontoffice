"""Luck and lineup efficiency over the season played: all-play, expected wins, and what the bench held.

Whatever the sport: a week won on points compares points, one won on
categories compares the categories each side wins. Every team is played
against every other each week for its all-play record, and the share of those
it wins is what a week against one opponent was worth in expectation.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Literal

from thefrontoffice.domain.models import (
    Absence,
    BenchedStart,
    Fortune,
    InjuryCost,
    LineupCost,
    LineupEfficiency,
    LineupPeriod,
    MissedGames,
    Outcome,
    PlayedWeek,
    ScoredCategory,
    SeasonLuck,
    SeasonResults,
    TeamLuck,
    TeamScore,
    WinLoss,
    median_outcomes,
    outcome,
)
from thefrontoffice.domain.ports import SeasonResultsProvider

LUCKY = 0.5
"""The wins over or under expectation at which a season reads as lucky or unlucky: half a week's result."""

Result = Literal["win", "loss", "tie"]
"""A result as the season page says it (`LineupCost.was`): the domain's `Outcome`, in the page's words."""

RESULT: dict[Outcome, Result] = {"won": "win", "lost": "loss", "drawn": "tie"}

RANK: dict[Result, int] = {"loss": 0, "tie": 1, "win": 2}
"""Results from worst to best: what tells a week turned better from one turned worse."""


def result(mine: TeamScore, theirs: TeamScore, categories: Sequence[ScoredCategory]) -> Result | None:
    """How `mine` fared against `theirs` in the same week: on points, or on the categories each won where
    `categories` names them. None where the two have nothing to compare."""
    if not categories:
        if mine.points is None or theirs.points is None:
            return None
        return _compare(mine.points, theirs.points)
    each = by_category(mine, theirs, categories)
    won, lost = sum(o == "win" for o in each.values()), sum(o == "loss" for o in each.values())
    return _compare(won, lost) if each else None


def by_category(mine: TeamScore, theirs: TeamScore, categories: Sequence[ScoredCategory]) -> dict[str, Result]:
    """How `mine` fared against `theirs` in each category both have a figure in, by its name."""
    found: dict[str, Result] = {}
    for category in categories:
        a, b = mine.categories.get(category.name), theirs.categories.get(category.name)
        if a is None or b is None:
            continue
        found[category.name] = _compare(b, a) if category.fewer_wins else _compare(a, b)
    return found


def _compare(a: float, b: float) -> Result:
    return RESULT[outcome(a, b)]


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


def median_results(week: PlayedWeek) -> dict[str, Result]:
    """Each team's result against the week's median, in a league that plays it: a win in the top half."""
    points = {score.team_id: score.points for score in week.scores if score.points is not None}
    return {team: RESULT[found] for team, found in median_outcomes(points).items()}


def season_luck(results: SeasonResults) -> SeasonLuck:
    """Every team's record, all-play record and luck over the weeks played, and your lineups against the best.

    A team's expected wins count only the weeks it played somebody: each is worth
    its all-play share that week. Its luck is its wins over them, a tie half one.
    Where the league also plays its median, that is a second result each week,
    expected at the same all-play share.
    """
    records: dict[str, WinLoss] = {}
    plays: dict[str, WinLoss] = defaultdict(WinLoss)
    expected: dict[str, float] = defaultdict(float)
    for week in results.weeks:
        everyone = all_play(week, results.categories)
        medians = median_results(week) if results.median else {}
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
            outcomes = [outcome, *([medians[score.team_id]] if score.team_id in medians else [])]
            games = weekly.wins + weekly.losses + weekly.ties
            for each in outcomes:
                records[score.team_id] = _add(records.get(score.team_id, WinLoss()), each)
                expected[score.team_id] += _wins(weekly) / games if games else 0.5
    costs = lineup_costs(results)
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
        lineup=_efficiency(results, costs),
        benched=benched(results.lineups or ()),
        costs=[cost for cost, _, _ in costs if cost.categories or cost.could != cost.was],
        injuries=injury_cost(results),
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
    rows: dict[tuple[int, str, bool], BenchedStart] = {}
    for period in periods:
        for row in period.benched:
            key = (row.week, row.player_id, row.armband)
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


def lineup_costs(results: SeasonResults) -> list[tuple[LineupCost, int, float]]:
    """Each week you played somebody, against the same week had every lineup in it been the best one
    (`week_costs`).

    On points the best week is yours plus what each lineup's best scored over it;
    on categories it is the week the provider re-scored (`PlayedWeek.best`), and
    a week it could not is left out.
    """
    gained: dict[int, float] = defaultdict(float)
    inferred: set[int] = set()
    for period in results.lineups or ():
        gained[period.week] += period.best - period.scored
        if period.inferred:
            inferred.add(period.week)
    return week_costs(results, lambda week, mine: _best(results, week, mine, gained.get(week.week, 0.0)), inferred)


Other = Callable[[PlayedWeek, TeamScore], TeamScore | None]
"""Your week with a different roster: the best lineups, or a healthy one; None where it cannot be had."""


def week_costs(
    results: SeasonResults, other: Other, inferred: set[int] | None = None
) -> list[tuple[LineupCost, int, float]]:
    """Each week you played somebody, against the same week with the `other` roster, with the categories that nets
    you (wins with it less wins with yours, never below nought) and what it adds: those categories, or points.

    A week the other roster cannot be had for is left out; `inferred` names the weeks it was inferred for.
    """
    costs = []
    for week in results.weeks:
        by_id = {score.team_id: score for score in week.scores}
        mine = by_id.get(results.mine)
        theirs = by_id.get(mine.opponent) if mine is not None else None
        changed = other(week, mine) if mine is not None else None
        if mine is None or theirs is None or changed is None:
            continue
        was, could = result(mine, theirs, results.categories), result(changed, theirs, results.categories)
        if was is None or could is None:
            continue
        before, after = by_category(mine, theirs, results.categories), by_category(changed, theirs, results.categories)
        flipped = [name for name, outcome in after.items() if outcome == "win" and before.get(name) != "win"]
        net = max(0, sum(o == "win" for o in after.values()) - sum(o == "win" for o in before.values()))
        added = float(net) if results.categories else (changed.points or 0.0) - (mine.points or 0.0)
        flagged = week.week in (inferred or set())
        costs.append(
            (LineupCost(week=week.week, was=was, could=could, categories=flipped, inferred=flagged), net, added)
        )
    return costs


def injury_cost(results: SeasonResults) -> InjuryCost | None:
    """What players out hurt cost your weeks (`PlayedWeek.healthy` against yours): what a healthy roster adds a
    week on average, the weeks it turns better, and who was out. None where the provider cannot read who was, or
    you played nobody."""
    if results.missed is None:
        return None
    costs = week_costs(results, lambda week, _: week.healthy)
    if not costs:
        return None
    return InjuryCost(
        unit="cats" if results.categories else "pts",
        weeks=len(costs),
        lost=round(sum(added for _, _, added in costs) / len(costs), 2),
        flipped=[cost for cost, _, _ in costs if RANK[cost.could] > RANK[cost.was]],
        absences=absences(results.missed, by_points=not results.categories),
    )


def absences(missed: Iterable[MissedGames], *, by_points: bool) -> list[Absence]:
    """Each player's weeks out hurt summed, the most games a healthy lineup would have started first."""
    rows: dict[str, Absence] = {}
    for row in missed:
        held = rows.get(row.player_id) or Absence(
            player_id=row.player_id, player=row.player, missed=0, started=0, lost=0.0 if by_points else None
        )
        rows[row.player_id] = held.model_copy(
            update={
                "missed": held.missed + row.missed,
                "started": held.started + row.started,
                "lost": round(held.lost + row.lost, 2) if held.lost is not None else None,
            }
        )
    return sorted((row for row in rows.values() if row.missed), key=lambda r: (-r.started, -r.missed, r.player.lower()))


def _best(results: SeasonResults, week: PlayedWeek, mine: TeamScore | None, gained: float) -> TeamScore | None:
    """Your week had every lineup in it been the best one: re-scored by the provider on categories, your points
    plus what the best lineups added on points; None where neither can be had."""
    if results.categories:
        return week.best
    if mine is None or mine.points is None or results.lineups is None:
        return None
    return replace(mine, points=mine.points + gained)


def _efficiency(results: SeasonResults, costs: Sequence[tuple[LineupCost, int, float]]) -> LineupEfficiency | None:
    """Your lineups against the best, with the categories they cost where weeks are won on categories."""
    if results.lineups is None:
        return None
    found = efficiency(results.lineups, results.unit)
    if not results.categories or not any(week.best is not None for week in results.weeks):
        return found
    return found.model_copy(update={"categories": sum(net for _, net, _ in costs)})
