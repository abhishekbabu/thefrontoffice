"""The rest of the regular season played many times over: who reaches the playoffs.

Generic, like the week's forecast. A provider describes the season — each
team's record, the fixtures left, how each team is expected to score in each
week — and this plays every remaining matchup, seeds the table by record and
then points for, and counts how often each team finishes in a playoff place.

The odds are also split on this week's result, because that is the part
still in the manager's hands: "74% win / 52% loss" says what this week is
worth in a way a single figure cannot.
"""

import logging
import math
import random
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from statistics import NormalDist

from thefrontoffice.application.builds import Builds, applied
from thefrontoffice.application.pricing import priced_with
from thefrontoffice.application.results import WORTH, result
from thefrontoffice.domain.models import (
    LIKELIHOODS,
    Fixture,
    PlayoffOdds,
    PriceCurve,
    SeasonInput,
    TeamOdds,
    TeamWeek,
    TradeIdea,
    TradeMarket,
    TradeOption,
    TradeRank,
    Trades,
    by_names,
    judge,
    outcome,
)
from thefrontoffice.domain.ports import SeasonProvider, TradeMarketProvider

logger = logging.getLogger(__name__)

NORMAL = NormalDist()

SEASONS = 5_000
"""Enough that a playoff chance moves by about a point between seeds."""

TRADES_SHOWN = 5

TRADES_TRIED = 12
"""Trades played out against the season, the best by points first, since each costs a simulation."""

TRADES_PER_TEAM = 3
"""So one manager's roster cannot fill the whole list with variations on a deal."""

MIN_TRADE_CHANGE = 0.005
"""Half a point of playoff chance: less than that is a trade that changes nothing worth asking for."""

MIN_THEIR_GAIN = 0.5
"""Points a week their starters must gain: the least that reads as a reason for them to say yes.
A market counted in another measure, or on another scale, names its own (`TradeMarket.least_their_gain`)."""

OUT_OF_IT = 0.05
"""Their playoff chance below which a manager has no lineup left to improve, only what he gives and gets to weigh."""

SAFE = 0.8
"""Your playoff chance above which a trade is for the points it adds over the rest of the season —
the regular season's weeks for seeding and a bye, the playoff weeks the table's simulation never
reaches — since from there a few points of chance are worth less than a better lineup."""

CLINCHED = 0.9
"""Your playoff chance above which the playoffs are what is left to play for: depth given up for a
starter must make the playoff lineup better, not only the weeks before it."""

MIN_TOTAL_GAIN = 3.0
"""Expected points over the rest of the season: less than about a point a playoff week is a trade
not worth the asking. A market on another scale names its own (`TradeMarket.least_total_gain`)."""

SHARED_FROM = 2
"""Trades naming the same pickup from which he is said once under the list rather than on each."""


def simulate_season(
    season: SeasonInput, simulations: int = SEASONS, *, tally: Counter[frozenset[str]] | None = None
) -> PlayoffOdds:
    """Play out the rest of the regular season `simulations` times.

    `tally`, where given, counts how this week went in each season played: the teams that won their head-to-head
    in it, so how often any set of this week's results comes about can be read off the same seasons.
    """
    rng = random.Random(season.seed)
    scoring = {(t.team_id, t.week): (t.mean, t.spread) for t in season.scoring}
    ids = [t.team_id for t in season.teams]
    made = dict.fromkeys(ids, 0)
    # Your playoff finishes, split by how this week went for you.
    split = {"win": [0, 0], "loss": [0, 0]}
    # Your fixtures won, by week: what each week still to play is worth to you on its own.
    won = Counter[int]()
    gauss = rng.gauss
    leads = [_leads(fixture.chances) for fixture in season.fixtures]
    ahead = sorted({fixture.week for fixture in season.fixtures if fixture.chances is not None})

    for _ in range(simulations):
        wins = {t.team_id: t.wins + WORTH["drawn"] * t.ties for t in season.teams}
        points = {t.team_id: t.points_for for t in season.teams}
        offset = {team: gauss(0.0, season.strength_error) if season.strength_error else 0.0 for team in ids}
        strength = _strengths(season, ids, ahead, gauss)
        this_week = ""
        winners: set[str] = set()
        for fixture, lead in zip(season.fixtures, leads, strict=True):
            if fixture.chances is None:
                home, away = (
                    _score(scoring, team, fixture.week, gauss, offset[team]) for team in (fixture.home, fixture.away)
                )
                points[fixture.home] += home
                points[fixture.away] += away
            else:
                # Won on categories: no score to add to points for, only who took the week.
                chances = fixture.chances
                if strength and lead:
                    week = fixture.week
                    chances = _shifted(chances, lead, strength[fixture.home, week] - strength[fixture.away, week])
                home, away = _drawn(chances, rng.random())
            for team, share in ((fixture.home, result(home, away)), (fixture.away, result(away, home))):
                wins[team] += share
            if tally is not None and fixture.week == season.week and home != away:
                winners.add(fixture.home if home > away else fixture.away)
            if season.mine in (fixture.home, fixture.away):
                mine = home if fixture.home == season.mine else away
                theirs = away if fixture.home == season.mine else home
                # A tie is not a win, here or in the split.
                won[fixture.week] += outcome(mine, theirs) == "won"
                if fixture.week == season.week:
                    this_week = "win" if outcome(mine, theirs) == "won" else "loss"
        if tally is not None:
            tally[frozenset(winners)] += 1
        seeded = sorted(ids, key=lambda team: (-wins[team], -points[team]))[: season.spots]
        for team in seeded:
            made[team] += 1
        if this_week:
            split[this_week][0] += season.mine in seeded
            split[this_week][1] += 1

    def chance(week_was: str) -> float | None:
        reached, played = split[week_was]
        return reached / played if played else None

    return PlayoffOdds(
        spots=season.spots,
        teams=sorted(
            (TeamOdds(team_id=t.team_id, name=t.name, playoffs=made[t.team_id] / simulations) for t in season.teams),
            key=lambda odds: -odds.playoffs,
        ),
        playoffs=made.get(season.mine, 0) / simulations,
        with_win=chance("win"),
        with_loss=chance("loss"),
        simulations=simulations,
        weeks={f.week: won[f.week] / simulations for f in season.fixtures if season.mine in (f.home, f.away)},
    )


def _score(
    scoring: dict[tuple[str, int], tuple[float, float]],
    team: str,
    week: int,
    gauss: Callable[[float, float], float],
    offset: float,
) -> float:
    """One team's score in one simulated week: around its mean and this season's offset, never below nought."""
    mean, spread = scoring.get((team, week), (0.0, 0.0))
    return max(0.0, gauss(mean + offset, spread) if spread else mean + offset)


def _strengths(
    season: SeasonInput, ids: list[str], ahead: list[int], gauss: Callable[[float, float], float]
) -> dict[tuple[str, int], float]:
    """Each team's offset from what its chances say, by week, for one simulated season: one draw it keeps all season
    (`chance_error`), and a walk away from it the further the week is from this one (`chance_drift`). Empty where the
    season is sure of its chances, so a league without that doubt draws nothing more."""
    if not (season.chance_error or season.chance_drift) or not ahead:
        return {}
    found: dict[tuple[str, int], float] = {}
    for team in ids:
        offset = gauss(0.0, season.chance_error) if season.chance_error else 0.0
        last = season.week
        for week in ahead:
            if season.chance_drift and week > last:
                offset += gauss(0.0, season.chance_drift * math.sqrt(week - last))
                last = week
            found[team, week] = offset
    return found


def _leads(chances: tuple[float, float] | None) -> tuple[float | None, float | None] | None:
    """A week's chances read as how far each side's margin sits above what it takes to win, in standard deviations:
    the scale a strength offset moves them on. A certain chance either way has no such reading and stays certain."""
    if chances is None:
        return None
    return _probit(chances[0]), _probit(chances[1])


def _probit(chance: float) -> float | None:
    return NORMAL.inv_cdf(chance) if 0.0 < chance < 1.0 else None


def _shifted(
    chances: tuple[float, float], lead: tuple[float | None, float | None], shift: float
) -> tuple[float, float]:
    """A week's chances with the home side `shift` standard deviations stronger than they say, the away side's
    chance lower by as much: the two still leave room for a draw, since moving one margin moves both thresholds."""
    return _moved(chances[0], lead[0], shift), _moved(chances[1], lead[1], -shift)


def _moved(chance: float, lead: float | None, shift: float) -> float:
    if lead is None:
        return chance
    return 0.5 * (1.0 + math.erf((lead + shift) / math.sqrt(2.0)))


def _drawn(chances: tuple[float, float], draw: float) -> tuple[float, float]:
    """A week decided on chances, as the two scores a result reads: one to nought either way, or level."""
    home_wins, away_wins = chances
    if draw < home_wins:
        return 1.0, 0.0
    if draw < home_wins + away_wins:
        return 0.0, 1.0
    return 0.0, 0.0


# ── this week, weighed in ───────────────────────────────────────────────────────


def chance_now(odds: PlayoffOdds, win: float | None) -> float:
    """Your playoff chance, with this week weighed by the week's own forecast where there is one.

    The season simulation scores this week from each team's average; the
    week's forecast knows the actual lineups and who is questionable, so
    where it exists it decides how likely the win and the loss are.
    """
    if win is None or odds.with_win is None or odds.with_loss is None:
        return odds.playoffs
    return win * odds.with_win + (1 - win) * odds.with_loss


class SeasonEngine:
    """A provider's regular season, simulated to its end."""

    def __init__(self, provider: SeasonProvider):
        self.provider = provider

    def odds(self, league_id: str, *, tally: Counter[frozenset[str]] | None = None) -> PlayoffOdds | None:
        """Every team's playoff chance; None where the season is over or there are no playoffs to reach. `tally`
        counts this week's winners in each season played (`simulate_season`)."""
        season = self.provider.season_input(league_id)
        if season is None or not season.spots:
            return None
        logger.info(f"Simulating {len(season.fixtures)} fixtures to the playoffs")
        return simulate_season(season, tally=tally)


class MarketEngine:
    """The trades worth offering, priced against the playoff race and the playoffs after it."""

    def __init__(
        self,
        provider: TradeMarketProvider,
        *,
        builds: Builds | None = None,
        curve: Callable[[], PriceCurve] | None = None,
    ):
        """`builds` is each league's build, which your weeks are measured under; None measures every category.
        `curve` is how names are priced, fit across every league (`pricing.PriceCurves`); None keeps the hand-set
        one."""
        self.provider = provider
        self.builds = builds
        self.curve = curve

    def trades(self, league_id: str) -> Trades:
        """The trades that would do most for you, best first; none past the deadline.

        A manager will take a trade near even in worth if it helps his
        starters, or if he has no playoff place left to chase — and never one
        giving a bigger name for a smaller (`judge`): the likelier to be taken
        are listed first. Which do most
        for you depends on where you stand: a team on the bubble needs its
        playoff chance, and a team already safe needs points — in the regular
        season left, for its seed, and in the playoff weeks, which the season's
        simulation never plays.

        Every trade is played out over the same seasons as the league without
        it — one seed, the same draws in the same order — so the difference is
        the trade and not the luck of two different sets of seasons.
        """
        build = applied(self.builds, league_id)
        window = self.provider.trade_window(league_id)
        if not window.open:
            return Trades(window=window, punted=build.punted)
        market = self.provider.trade_market(league_id, build=build)
        if market is None or not market.season.spots or not market.options:
            return Trades(window=window, punted=build.punted)
        market = priced_with(market, self.curve() if self.curve is not None else None)
        before = simulate_season(market.season)
        chances = {t.team_id: t.playoffs for t in before.teams}
        safe = before.playoffs >= SAFE

        def for_you(option: TradeOption) -> float:
            if safe:
                return _total(market, option.points, option.playoff_points, before.playoffs)
            return option.points

        clinched = before.playoffs >= CLINCHED
        acceptable = [
            option
            for option in market.options
            if plausible(market, option, chances) and not (clinched and _depth_for_nothing(option))
        ]
        tried = sorted(_per_team(acceptable, for_you), key=lambda option: -for_you(option))[:TRADES_TRIED]
        logger.info(f"Pricing {len(tried)} of {len(market.options)} trades against the playoff race")
        names = {t.team_id: t.name for t in market.season.teams}
        ideas = [priced(market, before, option, names) for option in tried]
        total_least = MIN_TOTAL_GAIN if market.least_total_gain is None else market.least_total_gain
        worth = [idea for idea in ideas if worth_offering(idea, total_least) and not long_shot(idea)]
        if safe:
            shown = sorted(worth, key=lambda idea: (likeliness(idea), -idea.total, -idea.playoffs_change))
        else:
            shown = sorted(worth, key=lambda idea: (likeliness(idea), -idea.playoffs_change, -idea.points))
        ranked_by: TradeRank = "total" if safe else "playoffs_change"
        return _said_once(shown[:TRADES_SHOWN]).model_copy(
            update={
                "ranked_by": ranked_by,
                "measure": market.measure,
                "window": window,
                "punted": build.punted,
            }
        )


def _total(market: TradeMarket, points: float, playoff_points: float | None, chance: float) -> float:
    """Points a week over the season left, summed: each regular-season week, and each playoff week
    weighed by the chance of playing in it.

    The playoff weeks count at the playoff chance alone, not shrinking round
    by round: a later round is less likely to be reached, but it is the one
    the title is decided in, and the two are taken to cancel.
    """
    return points * market.regular_weeks + chance * (playoff_points or 0.0) * market.playoff_weeks


def _said_once(ideas: list[TradeIdea]) -> Trades:
    """The list with nothing said twice: a pickup most trades share hoisted out of them, and each
    player's form said on the first trade he is in.

    Five trades freeing a spot for the same free agent are one fact about the
    wire, not five about the trades.
    """
    named = Counter(idea.pickup for idea in ideas if idea.pickup)
    shared = next((pickup for pickup, count in named.most_common(1) if count >= SHARED_FROM), "")
    said: set[str] = set()
    kept: list[TradeIdea] = []
    for idea in ideas:
        form = [line for line in idea.form if line.label not in said]
        said.update(line.label for line in form)
        pickup = "" if idea.pickup == shared else idea.pickup
        kept.append(idea.model_copy(update={"pickup": pickup, "form": form}))
    return Trades(ideas=kept, pickup=shared)


def _per_team(options: list[TradeOption], key: Callable[[TradeOption], float]) -> list[TradeOption]:
    """The best few with each team, and only the best way to get each of their players.

    Two offers for the same player that differ only in who goes with him are
    one idea, and the second crowds out a different one.
    """
    best: dict[tuple[str, tuple[str, ...]], TradeOption] = {}
    for option in sorted(options, key=lambda o: -key(o)):
        best.setdefault((option.team_id, option.receiving), option)
    kept: list[TradeOption] = []
    for team in dict.fromkeys(option.team_id for option in best.values()):
        kept += [o for o in best.values() if o.team_id == team][:TRADES_PER_TEAM]
    return kept


def _depth_for_nothing(option: TradeOption) -> bool:
    """More players given than got, for a playoff lineup no better: a clinched team's depth is its cover in
    the weeks that decide the title."""
    more = len(option.giving_ids) > len(option.receiving_ids)
    return more and option.playoff_points is not None and option.playoff_points <= 0


def worth_offering(idea: TradeIdea, total_least: float) -> bool:
    """It raises your playoff chance, or your points over the rest of the season by `total_least` without
    costing you that chance — and never a trade that loses you points both before the playoffs and in them."""
    if idea.points < 0 and idea.playoff_points is not None and idea.playoff_points < 0:
        return False
    if idea.playoffs_change >= MIN_TRADE_CHANGE:
        return True
    return idea.total >= total_least and idea.playoffs_change > -MIN_TRADE_CHANGE


def their_least(market: TradeMarket) -> float:
    """What a week the other side's lineup must gain for him to say yes, in the market's measure."""
    return MIN_THEIR_GAIN if market.least_their_gain is None else market.least_their_gain


def plausible(market: TradeMarket, option: TradeOption, chances: Mapping[str, float], *, gaining: bool = True) -> bool:
    """Whether the other side might take it, read before it is played out: no long shot on names, and — for a
    manager still chasing a place — a lineup that gains (`gaining`, as a trade found must), or at least does not
    lose (a player shopped, which is pitched to them rather than found for them)."""
    if by_names(market.perceived, option.receiving_ids, option.giving_ids, option.team_id) == "long_shot":
        return False
    least = their_least(market)
    out = chances.get(option.team_id, 0.0) < OUT_OF_IT
    return out or (option.their_points >= least if gaining else option.their_points > -least)


def long_shot(idea: TradeIdea) -> bool:
    return idea.acceptance is not None and idea.acceptance.likelihood == "long_shot"


def likeliness(idea: TradeIdea) -> int:
    """Where an idea sorts on acceptance: likely first, an idea never judged with them."""
    return LIKELIHOODS.index(idea.acceptance.likelihood) if idea.acceptance is not None else 0


def priced(market: TradeMarket, before: PlayoffOdds, option: TradeOption, names: dict[str, str]) -> TradeIdea:
    season = market.season
    after = simulate_season(
        replace(
            season,
            scoring=_with_rows(season.scoring, option.scoring),
            fixtures=_with_fixtures(season.fixtures, option.fixtures),
        )
    )

    def chance(odds: PlayoffOdds) -> float:
        return next((t.playoffs for t in odds.teams if t.team_id == option.team_id), 0.0)

    their_before, their_after = chance(before), chance(after)
    acceptance = judge(
        market.perceived,
        they_give=option.receiving_ids,
        they_get=option.giving_ids,
        their_points=option.their_points,
        their_least=their_least(market),
        their_playoffs_change=their_after - their_before,
        out_of_it=their_before < OUT_OF_IT,
        unit="categories" if market.measure == "categories" else "pts",
        team=option.team_id,
    )
    return TradeIdea(
        team_id=option.team_id,
        team=names.get(option.team_id, option.team_id),
        giving=list(option.giving),
        receiving=list(option.receiving),
        giving_ids=list(option.giving_ids),
        receiving_ids=list(option.receiving_ids),
        playoffs=after.playoffs,
        playoffs_change=after.playoffs - before.playoffs,
        their_playoffs_change=their_after - their_before,
        points=option.points,
        their_points=option.their_points,
        playoff_points=option.playoff_points,
        total=_total(market, option.points, option.playoff_points, after.playoffs),
        their_playoffs=their_before,
        pickup=option.pickup,
        form=list(option.form),
        acceptance=acceptance,
    )


def _with_fixtures(fixtures: tuple[Fixture, ...], rows: Iterable[Fixture]) -> tuple[Fixture, ...]:
    """The season's fixtures with some replaced: the same matchups, their chances after a trade."""
    replaced = {(row.week, row.home, row.away): row for row in rows}
    return tuple(replaced.get((row.week, row.home, row.away), row) for row in fixtures)


def _with_rows(scoring: tuple[TeamWeek, ...], rows: Iterable[TeamWeek]) -> tuple[TeamWeek, ...]:
    """The season's scoring with some team-weeks replaced."""
    replaced = {(row.team_id, row.week): row for row in rows}
    return tuple(replaced.get((row.team_id, row.week), row) for row in scoring)
