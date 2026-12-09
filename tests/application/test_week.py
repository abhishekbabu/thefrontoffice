"""Tests for the week as a manager reads it: `application/week.py`.

The provider and the simulations are stood in for, so each test can say what
the week must come back as when one of its parts is missing or fails.
"""

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime

import pytest
from support.simulation import FakeForecast, outcome
from support.stores import (
    FakeAnswers,
    FakeBuildStore,
    FakeForecastStore,
    FakeItemStates,
    FakeMoveStore,
    FakePlanStore,
    FakeUntouchable,
)

from thefrontoffice.application.accuracy import ForecastLog
from thefrontoffice.application.builds import Builds
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.forecasting import ForecastEngine
from thefrontoffice.application.items import ItemDecisions, item_scope
from thefrontoffice.application.plans import RosterPlans, plan_scope
from thefrontoffice.application.race import RaceEngine
from thefrontoffice.application.scouting import scout_scope
from thefrontoffice.application.season import SeasonEngine
from thefrontoffice.application.watchlist import WatchedPlayers
from thefrontoffice.application.week import WeekEngine
from thefrontoffice.domain.errors import FrontOfficeError, PlatformError
from thefrontoffice.domain.models import (
    NEEDS_SORT,
    Action,
    Build,
    CategoryLine,
    CategoryMatchup,
    ClaimWindow,
    DayRange,
    Fixture,
    ItemState,
    LeagueSchedule,
    LineupMove,
    MatchupInput,
    MoveBudget,
    PlannedMove,
    PlayerCard,
    PlayerPage,
    PlayerQuery,
    Race,
    Remembered,
    ScoredCategory,
    ScoutReport,
    SeasonInput,
    Side,
    Spot,
    StatLines,
    Summary,
    TaskVerdict,
    TeamNeeds,
    TeamRecord,
    TradeMarket,
    TradeWindow,
    WeekRange,
    WeekResult,
)

SWAP = Action(
    kind="lineup", urgency="soon", title="Start X over W", reason="", key="swap:x:w", player_id="x", replaces="w"
)
DEADLINE = Action(kind="trade", urgency="soon", title="Trade by week 11", reason="", key="deadline:11")
ADDS = MoveBudget(kind="adds", amount=2, limit=3)
CLAIM = ClaimWindow(player_id="c", clears=date(2026, 11, 25), missed=1)
CLAIMED = Action(kind="waiver", urgency="soon", title="Add C", reason="", key="add:c", player_id="c")
ADDED = Action(kind="waiver", urgency="soon", title="Add F", reason="", key="add:f", player_id="f")


class _Provider(FakeForecast):
    """A competition whose week, season and wire are fixed, and whose simulations can be made to fail."""

    def __init__(
        self,
        *,
        forecast_error: Exception | None = None,
        season_error: Exception | None = None,
        budget_error: Exception | None = None,
        claims_error: Exception | None = None,
        actions: list[Action] | None = None,
        wire: Sequence[str] = ("x",),
    ) -> None:
        super().__init__(forecast_error)
        self.wire = wire
        self.season_error = season_error
        self.budget_error = budget_error
        self.claims_error = claims_error
        self.actions = actions
        self.claimed: list[str] = []

    def move_budget(self, league_id: str) -> list[MoveBudget]:
        if self.budget_error:
            raise self.budget_error
        return [ADDS]

    def claim_windows(self, league_id: str, player_ids: Sequence[str]) -> list[ClaimWindow]:
        self.claimed = list(player_ids)
        if self.claims_error:
            raise self.claims_error
        return [CLAIM] if CLAIM.player_id in player_ids else []

    def summary(self, league_id: str) -> Summary:
        return Summary(actions=self.actions if self.actions is not None else [DEADLINE, SWAP])

    def schedule(self, league_id: str) -> LeagueSchedule:
        return LeagueSchedule()

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        return PlayerPage(players=[PlayerCard(player_id=pid, columns={"Player": pid.upper()}) for pid in self.wire])

    def matchup(self, candidates: Sequence[str]) -> MatchupInput | None:
        move = LineupMove(key="x>w", title="Start X over W", out=("w",), into=(outcome("x", 20, 25, 30),))
        return MatchupInput(mine=(outcome("w", 0, 5, 10),), theirs=(outcome("t", 10, 20, 30),), moves=(move,), seed=1)

    def season_input(self, league_id: str) -> SeasonInput | None:
        if self.season_error:
            raise self.season_error
        teams = (TeamRecord("1", "Me", 6, 0, 0, 900.0), TeamRecord("2", "Them", 0, 6, 0, 500.0))
        return SeasonInput(teams=teams, fixtures=(), scoring=(), spots=1, mine="1", week=7)


class _Window:
    """A league's trade window, open or closed, and nothing else of a trade market."""

    def __init__(self, *, open: bool) -> None:
        self.window = TradeWindow(open=open, closed_because=None if open else "deadline_passed")

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        return None

    def trade_window(self, league_id: str) -> TradeWindow:
        return self.window


def _engine(
    provider: _Provider,
    *,
    simulated: bool = True,
    store: FakeItemStates | None = None,
    answers: FakeAnswers | None = None,
    budgeted: bool = True,
    plans: RosterPlans | None = None,
    watching: WatchedPlayers | None = None,
    log: DecisionLog | None = None,
    forecasts: ForecastLog | None = None,
    trading: _Window | None = None,
    race: RaceEngine | None = None,
) -> WeekEngine:
    return WeekEngine(
        provider,
        key="nfl-sleeper",
        decisions=ItemDecisions(store or FakeItemStates(), clock=lambda: datetime(2026, 10, 25, tzinfo=UTC)),
        answers=answers or FakeAnswers(),
        forecast=ForecastEngine(provider) if simulated else None,
        season=SeasonEngine(provider) if simulated else None,
        budget=provider if budgeted else None,
        claims=provider,
        plans=plans,
        watching=watching,
        log=log,
        forecasts=forecasts,
        trading=trading,
        race=race,
    )


def test_the_to_do_list_is_ranked_by_what_each_move_does_to_the_chance() -> None:
    """Same urgency, so the swap that helps comes before the deadline that moves nobody."""
    view = _engine(_Provider()).week("L1")

    assert [a.key for a in view.summary.actions or []] == [SWAP.key, DEADLINE.key]


def test_the_managers_decisions_are_applied_after_the_ranking() -> None:
    store = FakeItemStates()
    store.save(item_scope("nfl-sleeper", "L1"), {SWAP.key: ItemState(key=SWAP.key, dismissed_as=SWAP.fingerprint)})

    actions = _engine(_Provider(), store=store).week("L1").summary.actions or []

    assert {a.key: a.mark.hidden for a in actions}[SWAP.key] == "dismissed"


def test_the_to_do_list_alone_is_ranked_and_marked_as_the_week_is() -> None:
    store = FakeItemStates()
    store.save(item_scope("nfl-sleeper", "L1"), {SWAP.key: ItemState(key=SWAP.key, dismissed_as=SWAP.fingerprint)})

    actions = _engine(_Provider(), store=store).to_do("L1").actions

    assert [(a.key, a.mark.hidden) for a in actions] == [(SWAP.key, "dismissed"), (DEADLINE.key, None)]
    assert actions[0].win_change is not None


class _Recorded(_Provider):
    def summary(self, league_id: str) -> Summary:
        return super().summary(league_id).model_copy(update={"mine": Side(name="Mine", record="7-5")})


def test_the_to_do_list_says_where_you_stand_your_record_and_chance_of_the_week() -> None:
    glance = _engine(_Recorded()).to_do("L1")

    assert glance.record == "7-5"
    assert glance.win is not None and 0 < glance.win < 1


class _Race:
    """A `RaceProvider` whose race this week is a winner-take-all for the one place, or fails to read."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def race(self, league_id: str) -> Race | None:
        if self.error is not None:
            raise self.error
        teams = (TeamRecord("1", "Mine", 7, 5, 0, 900.0), TeamRecord("2", "Theirs", 7, 5, 0, 800.0))
        return Race(teams=teams, fixtures=(Fixture(14, "1", "2"),), spots=1, mine="1", week=14)


def test_the_to_do_list_carries_your_race_while_this_week_settles_it() -> None:
    glance = _engine(_Provider(), race=RaceEngine(_Race())).to_do("L1")

    assert glance.race


def test_a_race_that_will_not_read_leaves_the_to_do_list_without_it() -> None:
    glance = _engine(_Provider(), race=RaceEngine(_Race(PlatformError("down")))).to_do("L1")

    assert glance.race == ""


def test_an_unforecast_week_has_no_chance_and_no_side_no_record() -> None:
    glance = _engine(_Provider(), simulated=False).to_do("L1")

    assert (glance.record, glance.win) == ("", None)


class _Faced(_Provider):
    def summary(self, league_id: str) -> Summary:
        return Summary(actions=[], window="Week 7", opponent=Side(name="Lizzo"))


def test_the_to_do_list_says_the_week_its_opponent_and_the_moves_left() -> None:
    glance = _engine(_Faced()).to_do("L1")

    assert (glance.window, glance.opponent, glance.budget) == ("Week 7", "Lizzo", [ADDS])


def test_a_league_that_rations_no_moves_has_none_left_to_say() -> None:
    assert _engine(_Faced(), budgeted=False).to_do("L1").budget == []


class _Idle(_Provider):
    def summary(self, league_id: str) -> Summary:
        return Summary()


def test_a_competition_with_no_to_do_list_has_nothing_to_do() -> None:
    assert _engine(_Idle(), simulated=False).to_do("L1").actions == []


class _Rostered(_Provider):
    """A week whose roster starts `starting`, with W and X held."""

    def __init__(self, starting: str) -> None:
        super().__init__()
        self.starting = starting

    def summary(self, league_id: str) -> Summary:
        rows = {pid: Spot(player_id=pid, player=pid.upper(), detail="", value="") for pid in ("w", "x")}
        mine = Side(name="Mine", lineup=[rows[self.starting]], bench=[r for p, r in rows.items() if p != self.starting])
        actions = [SWAP] if self.starting == "w" else []
        return Summary(actions=actions, mine=mine, weeks=WeekRange(week=7, current=7, first=1, last=17))


def test_a_suggested_move_the_roster_later_shows_made_is_logged_in_its_round() -> None:
    log = DecisionLog(FakeMoveStore())
    before, after = _Rostered("w"), _Rostered("x")

    _engine(before, simulated=False, log=log).week("L1")
    _engine(after, simulated=False, log=log).to_do("L1")

    [move] = log.made("nfl-sleeper", "L1")
    assert (move.key, move.week) == (SWAP.key, 7)


def test_the_weeks_first_forecast_is_kept_and_a_later_read_leaves_it() -> None:
    forecasts = ForecastLog(FakeForecastStore(), clock=lambda: datetime(2026, 10, 25, tzinfo=UTC))

    _engine(_Rostered("w"), forecasts=forecasts).week("L1")
    _engine(_Rostered("x"), forecasts=forecasts).to_do("L1")

    [kept] = forecasts.kept("nfl-sleeper", "L1")
    assert kept.week == 7 and 0 < kept.win < 1 and kept.result is None


class _Settled(_Rostered):
    def summary(self, league_id: str) -> Summary:
        return super().summary(league_id).model_copy(update={"result": WeekResult.on_points(90.0, 80.0)})


def test_a_week_already_settled_or_unnumbered_keeps_no_forecast() -> None:
    forecasts = ForecastLog(FakeForecastStore())

    _engine(_Settled("w"), forecasts=forecasts).week("L1")
    _engine(_Provider(), forecasts=forecasts).week("L1")

    assert forecasts.kept("nfl-sleeper", "L1") == []


def _judged(*tasks: Action) -> FakeAnswers:
    answers = FakeAnswers()
    report = ScoutReport(situation="", focus=[], moves=[], strategy="", tasks=list(tasks))
    answers.save(
        scout_scope("nfl-sleeper", "L1"),
        Remembered(answer=report, inputs="", answered_at=datetime(2026, 10, 24, tzinfo=UTC)),
    )
    return answers


AGREE = TaskVerdict(task="T1", decision="AGREE", reason="Clear upgrade.")


def test_each_item_carries_the_last_verdict_on_it() -> None:
    answers = _judged(SWAP.model_copy(update={"verdict": AGREE}))

    actions = {a.key: a for a in _engine(_Provider(), answers=answers).week("L1").summary.actions or []}

    assert (actions[SWAP.key].verdict, actions[SWAP.key].stale) == (AGREE, False)
    assert actions[DEADLINE.key].verdict is None


def test_a_verdict_on_an_item_that_has_changed_since_is_marked_stale() -> None:
    answers = _judged(SWAP.model_copy(update={"verdict": AGREE, "reason": "As it read last night."}))

    actions = {a.key: a for a in _engine(_Provider(), answers=answers).week("L1").summary.actions or []}

    assert (actions[SWAP.key].verdict, actions[SWAP.key].stale) == (AGREE, True)


class _Categories(_Provider):
    """A week won on categories, two of them, the first already decided and the second untouched by the forecast."""

    def summary(self, league_id: str) -> Summary:
        return Summary(
            categories=[
                CategoryLine(name="PTS", mine="120", theirs="100"),
                CategoryLine(name="DD", mine="1", theirs="0"),
            ]
        )

    def matchup(self, candidates: Sequence[str]) -> MatchupInput | None:
        scored = (ScoredCategory("PTS", "pts"),)
        week = CategoryMatchup(("pts",), scored, (), (), (120.0,), (100.0,))
        return MatchupInput(mine=(), theirs=(), categories=week)


def test_each_category_carries_the_chance_of_winning_it_where_the_forecast_played_it() -> None:
    view = _engine(_Categories()).week("L1")

    assert {line.name: line.win for line in view.summary.categories} == {"PTS": 1.0, "DD": None}
    assert view.forecast is not None and view.forecast.win == 1.0


def test_a_forecast_week_is_read_as_its_margins_in_the_format_it_is_scored() -> None:
    categories, points = _engine(_Categories()).week("L1").summary, _engine(_Provider()).week("L1").summary

    assert categories.contest is not None and categories.contest.format == "categories"
    assert [(line.name, line.mine, line.standing) for line in categories.contest.lines] == [("PTS", "120", "safe")]
    assert points.contest is not None and points.contest.format == "points"
    assert [m.key for m in points.contest.moves] == [SWAP.key]


def test_an_unforecast_week_has_no_contest() -> None:
    assert _engine(_Provider(), simulated=False).week("L1").summary.contest is None


def test_a_forecast_that_fails_still_leaves_the_week() -> None:
    view = _engine(_Provider(forecast_error=FrontOfficeError("down"))).week("L1")

    assert view.forecast is None and [a.key for a in view.summary.actions or []] == [DEADLINE.key, SWAP.key]


def test_playoff_odds_that_fail_still_leave_the_week() -> None:
    assert _engine(_Provider(season_error=FrontOfficeError("down"))).week("L1").odds is None


def test_a_competition_that_cannot_be_simulated_is_its_providers_week() -> None:
    view = _engine(_Provider(), simulated=False).week("L1")

    assert (view.forecast, view.odds) == (None, None)


def test_the_season_carries_this_weeks_chance_to_weigh_the_playoffs_by() -> None:
    view = _engine(_Provider()).season("L1")

    assert view.odds is not None and view.win is not None


def test_a_season_with_no_odds_does_not_simulate_the_week_for_nothing() -> None:
    provider = _Provider(season_error=FrontOfficeError("down"))

    view = _engine(provider).season("L1")

    assert view.odds is None and provider.asked == []


def test_the_wire_is_priced() -> None:
    priced = _engine(_Provider()).wire("L1", PlayerQuery())
    assert priced.chances and priced.priced


def test_a_priced_free_agent_carries_his_range_at_his_best_start() -> None:
    [card] = _engine(_Provider()).wire("L1", PlayerQuery()).page.players

    assert card.range is not None and (card.range.floor, card.range.ceiling) == (20.0, 30.0)


def test_each_row_the_forecast_drew_carries_his_range_and_the_rest_none() -> None:
    week = _engine(_Rostered("w")).week("L1").summary

    assert week.mine is not None
    [started], [benched] = week.mine.lineup, week.mine.bench
    assert started.range is not None and (started.range.floor, started.range.ceiling) == (0.0, 10.0)
    assert benched.range is not None and benched.range.median == 25.0
    assert week.opponent is None


def test_an_unforecast_week_has_no_ranges() -> None:
    week = _engine(_Rostered("w"), simulated=False).week("L1").summary

    assert week.mine is not None and week.mine.lineup[0].range is None


def test_a_failed_pricing_still_leaves_the_wire_page_unpriced() -> None:
    failed = _engine(_Provider(forecast_error=FrontOfficeError("down"))).wire("L1", PlayerQuery())
    assert failed.chances == [] and not failed.priced and failed.page.players


class _Split(_Categories):
    """A category week with one category close and one gone."""

    def summary(self, league_id: str) -> Summary:
        return Summary(actions=[])

    def matchup(self, candidates: Sequence[str]) -> MatchupInput | None:
        lines = (StatLines("a", ((10.0, 0.0),), games=1),)
        scored = (ScoredCategory("PTS", "pts"), ScoredCategory("BLK", "blk"))
        week = CategoryMatchup(("pts", "blk"), scored, lines, lines, (0.0, 0.0), (0.0, 50.0))
        return MatchupInput(mine=(), theirs=(), categories=week)


def test_a_category_week_leaves_its_close_and_lost_categories_to_the_contest_not_the_list() -> None:
    week = _engine(_Split()).week("L1").summary

    assert week.actions == []
    assert week.contest is not None and {line.standing for line in week.contest.lines} == {"close", "lost"}


def test_the_week_and_the_wire_carry_the_moves_left() -> None:
    engine = _engine(_Provider())

    assert engine.week("L1").summary.budget == [ADDS]
    assert engine.wire("L1", PlayerQuery()).page.budget == [ADDS]


def test_a_budget_that_fails_still_leaves_the_week_and_the_wire() -> None:
    engine = _engine(_Provider(budget_error=FrontOfficeError("teams down")))

    assert engine.week("L1").summary.budget == []
    assert engine.wire("L1", PlayerQuery()).page.players


def test_a_competition_that_rations_no_moves_shows_no_budget() -> None:
    assert _engine(_Provider(), budgeted=False).week("L1").summary.budget == []


def test_an_add_of_a_player_on_waivers_carries_when_his_claim_clears() -> None:
    provider = _Provider(actions=[CLAIMED, ADDED, DEADLINE])

    actions = _engine(provider, simulated=False).week("L1").summary.actions or []

    assert {a.key: a.claim for a in actions} == {"add:c": CLAIM, "add:f": None, "deadline:11": None}
    assert provider.claimed == ["c", "f"]


def test_windows_that_fail_still_leave_the_to_do_list() -> None:
    provider = _Provider(actions=[CLAIMED], claims_error=FrontOfficeError("wire down"))

    actions = _engine(provider, simulated=False).week("L1").summary.actions or []

    assert [a.claim for a in actions] == [None]


def test_a_free_agent_on_waivers_carries_when_his_claim_clears_as_a_to_do_add_does() -> None:
    provider = _Provider(wire=("c", "x"))

    players = _engine(provider).wire("L1", PlayerQuery()).page.players

    assert [p.claim for p in players] == [CLAIM, None]
    assert provider.claimed == ["c", "x"]


def test_windows_that_fail_still_leave_the_wire() -> None:
    provider = _Provider(wire=("c",), claims_error=FrontOfficeError("wire down"))

    assert [p.claim for p in _engine(provider).wire("L1", PlayerQuery()).page.players] == [None]


def test_a_list_without_adds_asks_for_no_windows() -> None:
    provider = _Provider()

    _engine(provider, simulated=False).week("L1")

    assert provider.claimed == []


def test_a_planned_move_whose_day_has_come_joins_the_to_do_list_and_takes_decisions_like_any_item() -> None:
    store = FakePlanStore()
    store.save(plan_scope("nfl-sleeper", "L1"), [PlannedMove(move_id="a", day=date(2026, 10, 25), drop_id="w")])
    plans = RosterPlans(store, "nfl-sleeper", FakeUntouchable(), today=lambda: date(2026, 10, 25))
    planned = plans.due("L1")[0]
    states = FakeItemStates()
    states.save(item_scope("nfl-sleeper", "L1"), {"plan:a": ItemState(key="plan:a", dismissed_as=planned.fingerprint)})

    actions = _engine(_Provider(), simulated=False, plans=plans, store=states).week("L1").summary.actions or []

    assert [a.key for a in actions] == [DEADLINE.key, SWAP.key, "plan:a"]
    assert actions[-1].mark.hidden == "dismissed"


class _OneOpen(WatchedPlayers):
    """A watchlist whose one watched player's role is open, and which records what the list already moves."""

    def __init__(self, error: Exception | None = None) -> None:
        self.skipped: set[str] = set()
        self.error = error

    def items(self, league_id: str, skip: Iterable[str] = ()) -> list[Action]:
        if self.error:
            raise self.error
        self.skipped = set(skip)
        return [Action(kind="waiver", urgency="soon", title="Add D", reason="", key="watch:d", player_id="d")]


def test_a_watched_players_add_joins_the_list_and_never_one_it_already_moves() -> None:
    watching = _OneOpen()

    actions = _engine(_Provider(actions=[SWAP]), simulated=False, watching=watching).week("L1").summary.actions or []

    assert [a.key for a in actions] == [SWAP.key, "watch:d"]
    assert watching.skipped == {"x", "w"}


def test_a_watchlist_that_fails_still_leaves_the_list() -> None:
    engine = _engine(_Provider(actions=[SWAP]), simulated=False, watching=_OneOpen(FrontOfficeError("down")))

    assert [a.key for a in engine.week("L1").summary.actions or []] == [SWAP.key]


class _Days(_Categories):
    """A category week that can be rebuilt as it stood entering a day: behind on points that morning."""

    def __init__(self, error: FrontOfficeError | None = None) -> None:
        super().__init__()
        self.day_error = error
        self.days_asked: list[date] = []

    def day_matchup(self, league_id: str, day: date) -> MatchupInput | None:
        self.days_asked.append(day)
        if self.day_error is not None:
            raise self.day_error
        scored = (ScoredCategory("PTS", "pts"),)
        return MatchupInput(mine=(), theirs=(), categories=CategoryMatchup(("pts",), scored, (), (), (90.0,), (100.0,)))


DAY = date(2026, 11, 25)
SHOWN = Summary(days=DayRange(day=DAY, first=date(2026, 11, 23), last=date(2026, 11, 29)))


def test_a_day_reads_the_weeks_margins_as_they_stood_entering_it() -> None:
    """Ahead on the week now, behind entering the day: the day's contest is the morning's."""
    provider = _Days()

    shown = _engine(provider).day("L1", SHOWN)

    assert provider.days_asked == [DAY]
    assert shown.contest is not None
    assert [(line.name, line.win, line.standing) for line in shown.contest.lines] == [("PTS", 0.0, "lost")]


class _RangedDays(_Days):
    """`_Days`, with W's games from the day on valued, so the day's rebuild ranges him."""

    def day_matchup(self, league_id: str, day: date) -> MatchupInput | None:
        scored = (ScoredCategory("PTS", "pts"),)
        lines = (StatLines("w", ((10.0,), (20.0,)), 2, values=(1.0, 2.0)),)
        week = CategoryMatchup(("pts",), scored, lines, (), (90.0,), (100.0,))
        return MatchupInput(mine=(), theirs=(), categories=week)


def _day_of(today: date) -> Summary:
    spot = Spot(player_id="w", player="W", detail="", value="")
    days = DayRange(day=DAY, first=date(2026, 11, 23), last=date(2026, 11, 29), today=today)
    return Summary(days=days, mine=Side(name="Mine", lineup=[spot]))


def test_today_and_a_day_to_come_range_each_player_from_the_day_on_and_a_day_gone_by_none() -> None:
    engine = _engine(_RangedDays())

    for today, ranged in ((DAY, True), (date(2026, 11, 24), True), (date(2026, 11, 26), False)):
        mine = engine.day("L1", _day_of(today)).mine
        assert mine is not None and (mine.lineup[0].range is not None) is ranged


def test_a_day_without_a_rebuild_or_a_forecast_is_the_day_alone() -> None:
    assert _engine(_Categories()).day("L1", SHOWN).contest is None
    assert _engine(_Days(), simulated=False).day("L1", SHOWN).contest is None
    assert _engine(_Days()).day("L1", Summary()).contest is None
    assert _engine(_Days(FrontOfficeError("down"))).day("L1", SHOWN).contest is None


# ── the wire by your needs ──────────────────────────────────────────────

POOL = [f"p{i:03d}" for i in range(130)]
SHORT = TeamNeeds(team_id="1", team="Me", is_mine=True, format="categories", weak=["AST"])
ADD_LATE = Action(
    kind="waiver", urgency="soon", title="Add P120", reason="", key="add:p120", player_id="p120", pickup="streamer"
)


class _Pooled(_Provider):
    """A wire of 130 in the competition's order, windowed as a provider pages it; p020 gives the most assists."""

    def __init__(self, *, needs_error: Exception | None = None, actions: list[Action] | None = None) -> None:
        super().__init__(actions=actions)
        self.needs_error = needs_error

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        kept = [pid for pid in POOL if not query.ids or pid in query.ids]
        cards = [
            PlayerCard(player_id=pid, columns={"Player": pid}, values={"AST": 9.0 if pid == "p020" else 1.0})
            for pid in kept
        ]
        window = cards[query.offset : query.offset + query.limit]
        return PlayerPage(players=window, total=len(cards), offset=query.offset, limit=query.limit)

    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        if self.needs_error:
            raise self.needs_error
        return [SHORT.model_copy(update={"is_mine": False, "team_id": "2"}), SHORT]


def _by_needs(provider: _Pooled) -> WeekEngine:
    engine = _engine(provider)
    engine.needs = provider
    return engine


def test_a_wire_by_your_needs_leads_with_the_to_do_lists_add_even_from_deep_in_the_pool() -> None:
    """The add the week's page names leads this one too, so the two never disagree on who is best."""
    page = _by_needs(_Pooled(actions=[ADD_LATE])).wire("L1", PlayerQuery(sort=NEEDS_SORT, limit=5)).page

    assert [c.player_id for c in page.players][:2] == ["p120", "p020"]
    assert [a.player_id for a in page.picks] == ["p120"]
    assert page.total == len(POOL)
    assert page.players[1].helps == ["AST"]


def test_past_the_pool_it_ranks_a_wire_by_your_needs_keeps_the_competitions_order() -> None:
    page = _by_needs(_Pooled(actions=[ADD_LATE])).wire("L1", PlayerQuery(sort=NEEDS_SORT, offset=100, limit=5)).page

    assert [c.player_id for c in page.players] == ["p099", "p100", "p101", "p102", "p103"]


def test_needs_that_fail_still_leave_the_wire_in_the_competitions_order_after_the_adds() -> None:
    provider = _Pooled(actions=[ADD_LATE], needs_error=FrontOfficeError("down"))
    page = _by_needs(provider).wire("L1", PlayerQuery(sort=NEEDS_SORT, limit=3)).page

    assert [c.player_id for c in page.players] == ["p120", "p000", "p001"]


class _NoWeek(_Pooled):
    def summary(self, league_id: str) -> Summary:
        raise FrontOfficeError("down")


def test_a_to_do_list_that_fails_still_leaves_the_wire_by_your_needs() -> None:
    page = _by_needs(_NoWeek()).wire("L1", PlayerQuery(sort=NEEDS_SORT, limit=2)).page

    assert [c.player_id for c in page.players] == ["p020", "p000"]
    assert page.picks == []


def test_a_wire_filtered_to_players_who_are_not_the_add_never_shows_it() -> None:
    query = PlayerQuery(sort=NEEDS_SORT, ids=["p001", "p002"])
    page = _by_needs(_Pooled(actions=[ADD_LATE])).wire("L1", query).page

    assert [c.player_id for c in page.players] == ["p001", "p002"]
    assert page.picks == []


def test_a_wire_by_your_needs_under_a_build_leaves_the_punted_need_out() -> None:
    """Punting AST, the only need: nobody is ranked up for assists, and the page says what was left out."""
    store = FakeBuildStore()
    Builds(store, "nfl-sleeper").save("L1", Build(punted=["AST"]))
    engine = _by_needs(_NoWeek())
    engine.builds = Builds(store, "nfl-sleeper")

    page = engine.wire("L1", PlayerQuery(sort=NEEDS_SORT, limit=2)).page

    assert [c.player_id for c in page.players] == ["p000", "p001"]
    assert page.punted == ["AST"]


def test_a_wire_in_the_competitions_order_says_no_build() -> None:
    store = FakeBuildStore()
    Builds(store, "nfl-sleeper").save("L1", Build(punted=["AST"]))
    engine = _by_needs(_Pooled())
    engine.builds = Builds(store, "nfl-sleeper")

    assert engine.wire("L1", PlayerQuery(limit=2)).page.punted == []


@pytest.mark.parametrize("open", [True, False])
def test_a_trade_item_is_kept_only_while_the_league_takes_trades(open: bool) -> None:
    keys = [a.key for a in _engine(_Provider(actions=[DEADLINE, SWAP]), trading=_Window(open=open)).to_do("L1").actions]

    assert (DEADLINE.key in keys, SWAP.key in keys) == (open, True)
