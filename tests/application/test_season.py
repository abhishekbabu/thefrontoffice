"""Tests for simulating the rest of a season: `application/season.py`.

Seasons here are built by hand, so each test can say what the simulation
must conclude — a team already through, one already out, a tiebreak —
without any sport's data.
"""

from collections import Counter
from dataclasses import replace
from datetime import date

from support.simulation import FEW, odds_split
from support.stores import FakeBuildStore

from thefrontoffice.application.builds import Builds
from thefrontoffice.application.season import (
    MarketEngine,
    SeasonEngine,
    chance_now,
    simulate_season,
)
from thefrontoffice.domain.models import (
    Build,
    Fixture,
    PerceivedMarket,
    PriceCurve,
    SeasonInput,
    Stat,
    TeamRecord,
    TeamWeek,
    TradeMarket,
    TradeOption,
    TradeWindow,
)


def _team(team_id: str, wins: int, losses: int = 0, points: float = 0.0) -> TeamRecord:
    return TeamRecord(team_id=team_id, name=team_id.upper(), wins=wins, losses=losses, ties=0, points_for=points)


def _season(
    teams: list[TeamRecord],
    fixtures: list[Fixture],
    means: dict[str, float],
    *,
    spots: int = 1,
    spread: float = 20.0,
    strength_error: float = 0.0,
    mine: str = "a",
) -> SeasonInput:
    weeks = {f.week for f in fixtures}
    return SeasonInput(
        teams=tuple(teams),
        fixtures=tuple(fixtures),
        scoring=tuple(TeamWeek(team, week, mean, spread) for team, mean in means.items() for week in weeks),
        spots=spots,
        mine=mine,
        week=min(weeks, default=1),
        strength_error=strength_error,
        seed=3,
    )


def _odds(season: SeasonInput) -> dict[str, float]:
    return {t.team_id: t.playoffs for t in simulate_season(season, FEW).teams}


def test_a_lead_nobody_can_catch_is_a_certain_place() -> None:
    season = _season(
        [_team("a", 9), _team("b", 2), _team("c", 1)],
        [Fixture(10, "a", "b"), Fixture(11, "b", "c")],
        {"a": 100, "b": 100, "c": 100},
    )

    odds = _odds(season)

    assert odds["a"] == 1.0 and odds["b"] == odds["c"] == 0.0


def test_level_records_are_settled_by_points_for() -> None:
    """Neither team plays again, so only the tiebreak separates them."""
    season = _season([_team("a", 5, points=700), _team("b", 5, points=650)], [], {})

    assert _odds(season) == {"a": 1.0, "b": 0.0}


def test_every_place_is_given_out_every_season() -> None:
    teams = [_team(t, 3) for t in "abcd"]
    season = _season(teams, [Fixture(8, "a", "b"), Fixture(8, "c", "d")], dict.fromkeys("abcd", 100.0), spots=2)

    assert sum(_odds(season).values()) == 2.0


def test_winning_this_week_is_worth_more_than_losing_it() -> None:
    season = _season(
        [_team("a", 4), _team("b", 4)],
        [Fixture(8, "a", "b"), Fixture(9, "a", "b")],
        {"a": 100, "b": 100},
    )

    odds = simulate_season(season, FEW)

    assert odds.with_win is not None and odds.with_loss is not None
    assert odds.with_win > odds.playoffs > odds.with_loss


def test_the_tally_counts_this_weeks_winners_in_every_season_played() -> None:
    """Only this week's head-to-heads: next week's winners are in no set, and every season is counted once."""
    season = _season(
        [_team("a", 4), _team("b", 4), _team("c", 4), _team("d", 4)],
        [Fixture(8, "a", "b"), Fixture(8, "c", "d"), Fixture(9, "a", "c")],
        {"a": 200, "b": 0, "c": 100, "d": 100},
        spread=1.0,
    )
    tally = Counter[frozenset[str]]()

    simulate_season(season, FEW, tally=tally)

    assert sum(tally.values()) == FEW
    assert all("a" in winners and len(winners) == 2 for winners in tally)


def test_a_week_off_has_no_result_to_split_on() -> None:
    season = _season([_team("a", 4), _team("b", 4), _team("c", 4)], [Fixture(8, "b", "c")], dict.fromkeys("abc", 100.0))

    odds = simulate_season(season, FEW)

    assert odds.with_win is None and odds.with_loss is None


def test_doubt_about_how_good_teams_are_pulls_the_favourite_back() -> None:
    teams, fixtures = [_team("a", 3), _team("b", 3)], [Fixture(w, "a", "b") for w in range(8, 12)]
    means = {"a": 115.0, "b": 100.0}

    sure = _odds(_season(teams, fixtures, means))["a"]
    unsure = _odds(_season(teams, fixtures, means, strength_error=30.0))["a"]

    assert 0.5 < unsure < sure


def test_the_same_season_gives_the_same_answer_every_time() -> None:
    season = _season([_team("a", 4), _team("b", 4)], [Fixture(8, "a", "b")], {"a": 100, "b": 100})

    assert simulate_season(season, FEW) == simulate_season(season, FEW)


# ── this week, weighed in ───────────────────────────────────────────────────────


def test_this_week_is_weighed_by_the_weeks_own_forecast() -> None:
    assert chance_now(odds_split(0.9, 0.5), win=0.75) == 0.8


def test_without_a_forecast_the_season_simulation_stands() -> None:
    assert chance_now(odds_split(0.9, 0.5), win=None) == 0.5


# ── weeks won on categories ─────────────────────────────────────────────────────


def test_a_week_won_on_categories_goes_to_whoever_its_chances_favour() -> None:
    """No score is drawn for it: a certain week is a certain win, and points for stay as they were."""
    season = _season([_team("a", 4), _team("b", 4)], [Fixture(8, "a", "b", chances=(1.0, 0.0))], {})

    assert _odds(season) == {"a": 1.0, "b": 0.0}


def test_each_week_left_carries_your_chance_of_winning_it() -> None:
    season = _season(
        [_team("a", 4), _team("b", 4), _team("c", 4)],
        [Fixture(8, "a", "b", chances=(1.0, 0.0)), Fixture(9, "b", "a", chances=(1.0, 0.0)), Fixture(10, "b", "c")],
        {"b": 50.0, "c": 50.0},
    )

    # A week you sit out has no chance of yours to carry.
    assert simulate_season(season, FEW).weeks == {8: 1.0, 9: 0.0}


def test_a_week_level_on_categories_is_a_draw_for_both() -> None:
    """Neither side can win it, so the half each takes leaves them level and the tiebreak decides."""
    season = _season(
        [_team("a", 4, points=10), _team("b", 4, points=20)], [Fixture(8, "a", "b", chances=(0.0, 0.0))], {}
    )

    assert _odds(season) == {"a": 0.0, "b": 1.0}


def test_an_even_category_week_splits_the_place_evenly() -> None:
    season = _season([_team("a", 4), _team("b", 4)], [Fixture(8, "a", "b", chances=(0.5, 0.5))], {})

    odds = simulate_season(season, FEW)

    assert 0.4 < odds.playoffs < 0.6
    assert odds.with_win == 1.0 and odds.with_loss == 0.0


def _category_league(*, chance_error: float = 0.0, chance_drift: float = 0.0) -> SeasonInput:
    """Ten teams, six places, twelve weeks left: "a" at 1-5 with a 30% chance any week, "b" at 5-1 with 70%,
    the other eight at 3-3 and even with each other."""
    ids = list("abcdefghij")
    records = {"a": (1, 5), "b": (5, 1)}

    def chance(home: str, away: str) -> float:
        set_by = {"a": 0.3, "b": 0.7}
        if home in set_by:
            return set_by[home]
        return 1 - set_by[away] if away in set_by else 0.5

    fixtures = []
    for week in range(7, 19):
        # The circle method: a different opponent each week, everyone playing once.
        turn = week - 7
        ring = [ids[0], *(ids[1:][turn:] + ids[1:][:turn])]
        for home, away in zip(ring[:5], reversed(ring[5:]), strict=True):
            p = chance(home, away)
            fixtures.append(Fixture(week, home, away, chances=(p, 1 - p)))
    return SeasonInput(
        teams=tuple(_team(t, *records.get(t, (3, 3))) for t in ids),
        fixtures=tuple(fixtures),
        scoring=(),
        spots=6,
        mine="a",
        week=7,
        chance_error=chance_error,
        chance_drift=chance_drift,
        seed=3,
    )


def test_twelve_category_weeks_left_leave_a_1_5_team_a_chance_and_a_5_1_team_no_certainty() -> None:
    """Each week a fresh coin on today's rosters leaves the tails empty; a team that may be better or worse than
    its chances say all season, and drifts further the longer there is to go, keeps them."""
    sure = _odds(_category_league())
    unsure = _odds(_category_league(chance_error=0.5, chance_drift=0.3))

    assert 3 * sure["a"] < unsure["a"] < 0.35
    assert 0.85 < unsure["b"] < 0.95 < sure["b"]


def test_doubt_about_category_chances_draws_toward_even_far_more_than_near() -> None:
    """Your chance of winning a week: the first still near what the rosters say, the last drifted toward a toss."""
    weeks = simulate_season(_category_league(chance_drift=0.3), FEW).weeks

    assert weeks[7] < weeks[18] < 0.5


def test_a_certain_category_week_stays_certain_however_unsure_the_teams() -> None:
    season = _season([_team("a", 4), _team("b", 4)], [Fixture(8, "a", "b", chances=(1.0, 0.0))], {})

    assert _odds(replace(season, chance_error=1.0, chance_drift=1.0)) == {"a": 1.0, "b": 0.0}


def test_doubt_about_category_chances_leaves_a_points_season_as_it_was() -> None:
    teams, fixtures = [_team("a", 3), _team("b", 3)], [Fixture(w, "a", "b") for w in range(8, 12)]
    season = _season(teams, fixtures, {"a": 115.0, "b": 100.0}, strength_error=10.0)

    unsure = replace(season, chance_error=0.5, chance_drift=0.3)

    assert simulate_season(unsure, FEW) == simulate_season(season, FEW)


OPEN = TradeWindow(open=True)


class _Over:
    def season_input(self, league_id: str) -> SeasonInput | None:
        return None

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        return None

    def trade_window(self, league_id: str) -> TradeWindow:
        return OPEN


def test_a_season_with_nothing_left_to_play_for_has_no_odds() -> None:
    assert SeasonEngine(_Over()).odds("L1") is None


# ── pricing trades ──────────────────────────────────────────────────────

# Two places for three teams level on record: who gets them is the season left.
RACE = _season(
    [_team("a", 5), _team("b", 5), _team("c", 5)],
    [Fixture(10, "a", "b"), Fixture(11, "a", "c"), Fixture(11, "b", "c"), Fixture(12, "b", "c")],
    {"a": 100, "b": 100, "c": 100},
    spots=1,
)


def _trade(
    team: str,
    mine: float,
    theirs: float,
    name: str = "X",
    *,
    season: SeasonInput = RACE,
    playoff: float | None = None,
    get: str = "Y",
) -> TradeOption:
    """A trade with `team` that moves your mean to `mine` and theirs to `theirs` in every week."""
    weeks = {f.week for f in season.fixtures}
    return TradeOption(
        team_id=team,
        giving=(name,),
        receiving=(get,),
        giving_ids=(name.lower(),),
        receiving_ids=(get.lower(),),
        points=mine - 100,
        their_points=theirs - 100,
        scoring=tuple(TeamWeek(t, w, mean, 20.0) for t, mean in (("a", mine), (team, theirs)) for w in weeks),
        playoff_points=playoff,
    )


class _Market:
    def __init__(
        self,
        *options: TradeOption,
        season: SeasonInput = RACE,
        regular_weeks: int = 3,
        window: TradeWindow = OPEN,
        perceived: PerceivedMarket | None = None,
    ) -> None:
        self.options = options
        self.season = season
        self.regular_weeks = regular_weeks
        self.window = window
        self.perceived = perceived
        self.searched = False

    def trade_window(self, league_id: str) -> TradeWindow:
        return self.window

    def season_input(self, league_id: str) -> SeasonInput | None:
        return self.season

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        self.build = build
        self.searched = True
        return TradeMarket(
            season=self.season,
            options=self.options,
            regular_weeks=self.regular_weeks,
            playoff_weeks=3,
            perceived=self.perceived,
        )


def test_the_trades_are_priced_under_the_leagues_build_and_say_so() -> None:
    store = FakeBuildStore()
    Builds(store, "nba-yahoo").save("L1", Build(punted=["AST"]))
    market = _Market(_trade("b", mine=115, theirs=101))

    trades = MarketEngine(market, builds=Builds(store, "nba-yahoo")).trades("L1")

    assert market.build == Build(punted=["AST"])
    assert trades.punted == ["AST"]


def test_without_a_build_the_trades_are_priced_on_every_category() -> None:
    market = _Market(_trade("b", mine=115, theirs=101))

    assert MarketEngine(market).trades("L1").punted == []
    assert market.build == Build()


def test_a_trade_that_makes_you_stronger_raises_your_playoff_chance() -> None:
    [idea] = MarketEngine(_Market(_trade("b", mine=115, theirs=101))).trades("L1").ideas

    assert idea.playoffs_change > 0


def test_an_idea_carries_its_players_ids_to_open_them_by() -> None:
    [idea] = MarketEngine(_Market(_trade("b", mine=115, theirs=101))).trades("L1").ideas

    assert (idea.giving_ids, idea.receiving_ids) == (["x"], ["y"])


def test_a_trade_that_changes_nothing_is_not_offered() -> None:
    assert MarketEngine(_Market(_trade("b", mine=100, theirs=100))).trades("L1").ideas == []


def test_trades_are_ranked_on_the_playoff_chance_not_on_points() -> None:
    """More points for you can be worth less, when the trade makes a team you are racing as strong as it makes you."""
    rival = _trade("b", mine=110, theirs=110, name="to the rival")
    other = _trade("c", mine=108, theirs=101, name="elsewhere")

    ideas = MarketEngine(_Market(rival, other)).trades("L1").ideas

    assert [i.giving for i in ideas][0] == ["elsewhere"]


def test_what_a_trade_hands_the_other_side_is_counted() -> None:
    [idea] = MarketEngine(_Market(_trade("b", mine=115, theirs=110))).trades("L1").ideas

    assert idea.their_playoffs_change > 0


def test_a_trade_giving_a_late_name_for_a_star_is_never_listed_however_much_it_does_for_you() -> None:
    names = PerceivedMarket(ranks={"x": 55.0, "star": 8.0, "peer": 50.0}, rostered=130)
    star = _trade("b", mine=125, theirs=101, get="Star")
    peer = _trade("c", mine=106, theirs=101, get="Peer")

    ideas = MarketEngine(_Market(star, peer, perceived=names)).trades("L1").ideas

    assert [i.receiving_ids for i in ideas] == [["peer"]]
    assert ideas[0].acceptance is not None and ideas[0].acceptance.likelihood == "likely"


def test_a_trade_they_might_take_is_listed_after_those_they_would() -> None:
    names = PerceivedMarket(ranks={"x": 55.0, "reach": 28.0, "peer": 50.0}, rostered=130)
    reach = _trade("b", mine=120, theirs=101, get="Reach")
    peer = _trade("c", mine=106, theirs=101, get="Peer")

    ideas = MarketEngine(_Market(reach, peer, perceived=names)).trades("L1").ideas

    assert [i.acceptance.likelihood for i in ideas if i.acceptance] == ["likely", "maybe"]


def test_no_market_is_no_trades() -> None:
    assert MarketEngine(_Over()).trades("L1").ideas == []


# Two of the three can still reach the one place; "d" has lost every game and cannot.
OUT = _season(
    [_team("a", 5), _team("b", 5), _team("d", 0, losses=10)],
    [Fixture(10, "a", "b"), Fixture(11, "a", "d"), Fixture(11, "b", "d")],
    {"a": 100, "b": 100, "d": 100},
    spots=1,
)


def test_a_trade_that_does_nothing_for_a_contenders_lineup_is_not_offered() -> None:
    """A manager still chasing a place wants his starters better for it."""
    assert MarketEngine(_Market(_trade("b", mine=115, theirs=100), season=OUT)).trades("L1").ideas == []


def test_a_team_out_of_the_race_is_offered_a_trade_on_worth_alone() -> None:
    """With no place left to chase, his lineup is nothing to him; what he gets back is."""
    [idea] = MarketEngine(_Market(_trade("d", mine=115, theirs=100), season=OUT)).trades("L1").ideas

    assert idea.team == "D" and idea.their_playoffs < 0.05


# You have nine wins to everyone else's two: the place is yours whatever you do.
SAFE_SEASON = _season(
    [_team("a", 9), _team("b", 2), _team("c", 2)],
    [Fixture(10, "a", "b"), Fixture(11, "a", "c")],
    {"a": 100, "b": 100, "c": 100},
    spots=1,
)


def test_a_safe_team_is_offered_the_most_points_over_the_rest_of_the_season() -> None:
    """Regular-season weeks still count once the place is safe: the seed and a bye ride on them.

    A trade worth +7 in each of three regular weeks and -0.25 in each of three
    playoff weeks beats one worth -2 now and +4 in December.
    """
    now = _trade("b", mine=107, theirs=101, name="for now", season=SAFE_SEASON, playoff=-0.25, get="now")
    later = _trade("c", mine=98, theirs=101, name="for December", season=SAFE_SEASON, playoff=4.0, get="later")

    trades = MarketEngine(_Market(now, later, season=SAFE_SEASON)).trades("L1")

    assert [i.giving for i in trades.ideas] == [["for now"], ["for December"]]
    assert [round(i.total, 1) for i in trades.ideas] == [20.2, 6.0]
    # The list says which figure it is ordered by, so the page can mark that column.
    assert trades.ranked_by == "total"


def _two_for_one(playoff: float, name: str) -> TradeOption:
    option = _trade("b", mine=107, theirs=101, name=name, season=SAFE_SEASON, playoff=playoff, get=name)
    return replace(option, giving=(name, "Depth"), giving_ids=(name.lower(), "depth"))


def test_a_clinched_team_gives_no_depth_for_a_playoff_lineup_no_better() -> None:
    """+7 a week before the playoffs is a seed; the two players it costs are the cover in the weeks that count."""
    flat = _two_for_one(playoff=0.0, name="flat")
    better = _two_for_one(playoff=1.0, name="better")
    even = _trade("c", mine=107, theirs=101, name="one for one", season=SAFE_SEASON, playoff=0.0)

    ideas = MarketEngine(_Market(flat, better, even, season=SAFE_SEASON)).trades("L1").ideas

    assert {i.giving[0] for i in ideas} == {"better", "one for one"}


def test_a_team_short_of_clinching_still_trades_depth_for_its_regular_season() -> None:
    option = replace(_trade("b", mine=115, theirs=101, playoff=-1.0), giving=("X", "Depth"), giving_ids=("x", "depth"))

    assert MarketEngine(_Market(option)).trades("L1").ideas


def test_a_playoff_week_counts_at_the_chance_of_playing_in_it() -> None:
    # Safe, at about 85%, but with a place still to lose.
    season = _season(
        [_team("a", 7), _team("b", 5), _team("c", 2)],
        [
            Fixture(10, "a", "b"),
            Fixture(11, "a", "c"),
            Fixture(11, "b", "c"),
            Fixture(12, "b", "c"),
            Fixture(12, "a", "c"),
        ],
        {"a": 100, "b": 100, "c": 100},
    )
    option = _trade("c", mine=101, theirs=101, season=season, playoff=10.0)

    [idea] = MarketEngine(_Market(option, season=season, regular_weeks=2)).trades("L1").ideas

    assert 0.8 < idea.playoffs < 1
    assert idea.total == 1 * 2 + idea.playoffs * 10.0 * 3


def test_a_trade_that_loses_points_before_the_playoffs_and_in_them_is_not_offered() -> None:
    """Even where weakening a rival raises your playoff chance."""
    option = replace(_trade("b", mine=99, theirs=70, playoff=-1.0), their_points=1.0)

    assert MarketEngine(_Market(option)).trades("L1").ideas == []


def test_a_safe_team_without_playoff_projections_is_ranked_on_the_regular_season() -> None:
    # Safe, at about 85%, but with a place still to lose.
    season = _season(
        [_team("a", 7), _team("b", 5), _team("c", 2)],
        [
            Fixture(10, "a", "b"),
            Fixture(11, "a", "c"),
            Fixture(11, "b", "c"),
            Fixture(12, "b", "c"),
            Fixture(12, "a", "c"),
        ],
        {"a": 100, "b": 100, "c": 100},
    )

    trades = MarketEngine(_Market(_trade("c", mine=115, theirs=101, season=season), season=season)).trades("L1")

    assert trades.ideas and trades.ranked_by == "total"


def test_a_team_on_the_bubble_is_offered_its_playoff_chance_before_its_december() -> None:
    """A better December lineup is no use to a team that does not get there."""
    december = _trade("b", mine=100, theirs=101, name="for December", playoff=20.0, get="later")
    now = _trade("c", mine=110, theirs=101, name="for now", playoff=1.0, get="now")

    trades = MarketEngine(_Market(december, now)).trades("L1")

    assert [i.giving for i in trades.ideas] == [["for now"], ["for December"]]
    assert trades.ranked_by == "playoffs_change"


def test_two_offers_for_the_same_player_are_one_idea() -> None:
    """Who goes with him is a detail; the second crowds a different trade off the list."""
    first = _trade("b", mine=115, theirs=101, name="one")
    second = _trade("b", mine=114, theirs=101, name="other")

    ideas = MarketEngine(_Market(first, second)).trades("L1").ideas

    assert [i.giving for i in ideas] == [["one"]]


def test_a_pickup_most_trades_share_is_said_once_for_the_list() -> None:
    """Freeing a spot for the same free agent is one fact about the wire, not one per trade."""
    shared = [replace(_trade(t, mine=115, theirs=101, get=t), pickup="Wire TE (TE)") for t in ("b", "c")]

    trades = MarketEngine(_Market(*shared)).trades("L1")

    assert trades.pickup == "Wire TE (TE)"
    assert [i.pickup for i in trades.ideas] == ["", ""]


def test_a_pickup_on_one_trade_alone_stays_on_it() -> None:
    first = replace(_trade("b", mine=115, theirs=101, get="b"), pickup="Wire TE (TE)")
    second = replace(_trade("c", mine=114, theirs=101, get="c"), pickup="Wire RB (RB)")

    trades = MarketEngine(_Market(first, second)).trades("L1")

    assert trades.pickup == ""
    assert sorted(i.pickup for i in trades.ideas) == ["Wire RB (RB)", "Wire TE (TE)"]


def test_a_players_pricing_is_said_on_the_first_trade_he_is_in() -> None:
    line = Stat(label="Lead Back", value="priced 16.0 a week, projected 12.4: snaps 32→77% in week 9")
    other = Stat(label="Slot WR", value="priced 9.0 a week, projected 11.0: targets down")
    first = replace(_trade("b", mine=115, theirs=101, get="b"), form=(line,))
    second = replace(_trade("c", mine=114, theirs=101, get="c"), form=(line, other))

    ideas = MarketEngine(_Market(first, second)).trades("L1").ideas

    assert [i.form for i in ideas] == [[line], [other]]


# ── a market on another scale ───────────────────────────────────────────────────


def _category_trade(team: str, mine: float, *, their_gain: float = 0.3, total: float = 1.0) -> TradeOption:
    """A trade with `team` that gives you `mine` of each remaining week against it, counted in categories."""
    weeks = sorted({f.week for f in CATEGORY_RACE.fixtures})
    return TradeOption(
        team_id=team,
        giving=("X",),
        receiving=("Y",),
        points=total / len(weeks),
        their_points=their_gain,
        scoring=(),
        fixtures=tuple(Fixture(w, "a", team, chances=(mine, 1 - mine)) for w in weeks),
    )


CATEGORY_RACE = _season(
    [_team("a", 5), _team("b", 5)],
    [Fixture(w, "a", "b", chances=(0.5, 0.5)) for w in (10, 11, 12)],
    {},
)


class _CategoryMarket:
    def __init__(self, *options: TradeOption, their_least: float = 0.1, total_least: float = 0.5) -> None:
        self.options = options
        self.their_least, self.total_least = their_least, total_least

    def trade_window(self, league_id: str) -> TradeWindow:
        return TradeWindow(open=True, deadline=date(2027, 2, 25))

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        return TradeMarket(
            season=CATEGORY_RACE,
            options=self.options,
            regular_weeks=3,
            playoff_weeks=0,
            measure="categories",
            deadline=date(2027, 2, 25),
            least_their_gain=self.their_least,
            least_total_gain=self.total_least,
        )


def test_a_trade_won_on_categories_is_played_out_on_its_own_chances() -> None:
    """The trade's fixtures replace the season's: certain weeks against the partner make a certain place."""
    trades = MarketEngine(_CategoryMarket(_category_trade("b", mine=1.0))).trades("L1")

    assert [round(i.playoffs, 2) for i in trades.ideas] == [1.0]


def test_a_market_says_what_its_figures_count_and_when_trading_ends() -> None:
    trades = MarketEngine(_CategoryMarket(_category_trade("b", mine=1.0))).trades("L1")

    assert (trades.measure, trades.window.deadline) == ("categories", date(2027, 2, 25))


def test_a_market_on_its_own_scale_sets_what_the_other_side_must_gain() -> None:
    """A tenth of a category a week is reason enough in categories, though short of football's half-point."""
    market = _CategoryMarket(_category_trade("b", mine=1.0, their_gain=0.2), their_least=0.1)
    stingy = _CategoryMarket(_category_trade("b", mine=1.0, their_gain=0.2), their_least=0.5)

    assert len(MarketEngine(market).trades("L1").ideas) == 1
    assert MarketEngine(stingy).trades("L1").ideas == []


# ── the trade window ────────────────────────────────────────────────────


def test_a_closed_window_lists_no_trade_and_searches_none() -> None:
    closed = TradeWindow(open=False, closed_because="deadline_passed", deadline=date(2026, 11, 22))
    market = _Market(_trade("b", 120, 101), window=closed)

    trades = MarketEngine(market).trades("L1")

    assert trades.ideas == [] and trades.window == closed and not market.searched


def test_an_open_window_comes_back_with_the_trades() -> None:
    assert MarketEngine(_Market(_trade("b", 120, 101))).trades("L1").window.open


def test_names_are_priced_on_the_curve_fit_across_every_league() -> None:
    """A flat enough curve calls a late name for a star a fair swap; the reason says what the curve was fit on."""
    names = PerceivedMarket(ranks={"x": 55.0, "star": 8.0}, rostered=130)
    flat = PriceCurve(spread=0.5, trades=20, leagues=3, fitted=True)
    star = _trade("b", mine=125, theirs=101, get="Star")

    [idea] = MarketEngine(_Market(star, perceived=names), curve=lambda: flat).trades("L1").ideas

    assert idea.acceptance is not None and idea.acceptance.reasons[-2:] == [flat.reason, flat.weights.reason]
