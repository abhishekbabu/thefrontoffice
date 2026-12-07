"""What the Sleeper football provider hands the planner: the outlook's weeks in projected points, the free agents
projected most paired with the to-do's drops, and the adds a plan makes a week — and the plan made of them."""

from dataclasses import replace

from support.nfl import SLEEPER_USER_ID, FakeSleeper, nfl_provider, proj
from support.stores import FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.nfl.planner import WEEKLY_ADDS
from thefrontoffice.adapters.outbound.platforms.sleeper.types import PlayerMeta, ScheduledGame, SleeperRoster
from thefrontoffice.application.planning import plan_moves
from thefrontoffice.domain.ports import MovePlanProvider

MINE = {
    "qb1": proj("qb1", "Star QB", "QB", 22.0),
    "rb1": proj("rb1", "Good RB", "RB", 18.0),
    "rb2": proj("rb2", "Bad RB", "RB", 4.0),
    "wr8": proj("wr8", "Steady WR", "WR", 10.0, team="MIA", opp="BUF"),
}
WIRE = {
    "qb9": proj("qb9", "Spare QB", "QB", 16.0, team="NYJ", opp="MIA"),
    "rb9": proj("rb9", "Spare RB", "RB", 12.0, team="NYJ", opp="MIA"),
}
BYE_WEEK = 5
"""Buffalo's bye: the quarterback and the good back on the sideline at once."""


def _client() -> FakeSleeper:
    """Week 3 being played; one quarterback, one back and one receiver start, and a bench spot holds Bad RB."""
    client = FakeSleeper(
        projections={**MINE, **WIRE},
        rosters=[
            SleeperRoster(
                roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=list(MINE), starter_ids=["qb1", "rb1", "wr8"]
            )
        ],
        season_schedule=[
            ScheduledGame(week=w, date="", home="BUF", away="MIA")
            if w != BYE_WEEK
            else ScheduledGame(week=w, date="", home="MIA", away="NYJ")
            for w in range(3, 8)
        ],
    )
    client.weekly_projections[BYE_WEEK] = {"wr8": replace(MINE["wr8"], opponent="NYJ"), **WIRE}
    client.players_catalog = {
        pid: PlayerMeta(player_id=pid, name=p.name, position=p.position, team=p.team)
        for pid, p in {**MINE, **WIRE}.items()
    }
    client.league = replace(client.league, roster_positions=["QB", "RB", "WR", "BN"])
    return client


def test_the_weeks_are_the_outlooks_valued_in_the_best_lineups_projected_points() -> None:
    provider = nfl_provider(_client())
    assert isinstance(provider, MovePlanProvider)

    inputs = provider.plan_inputs("L1")

    assert [(p.period, p.label) for p in inputs.periods] == [(4, "Week 4"), (5, "Week 5"), (6, "Week 6"), (7, "Week 7")]
    assert [p.base for p in inputs.periods] == [50.0, 10.0, 50.0, 50.0]  # the bye leaves Steady WR alone


def test_each_free_agent_is_offered_over_the_to_dos_drop_gaining_only_where_the_lineup_takes_him() -> None:
    inputs = nfl_provider(_client()).plan_inputs("L1")

    gains = {(m.add_id, m.drop_id): m.gains for m in inputs.candidates}
    assert gains == {("qb9", "rb2"): [0.0, 16.0, 0.0, 0.0], ("rb9", "rb2"): [0.0, 12.0, 0.0, 0.0]}


def test_sleeper_sets_no_weekly_limit_so_the_plan_makes_a_few_adds_a_week_that_never_carry_over() -> None:
    inputs = nfl_provider(_client()).plan_inputs("L1")

    assert (inputs.allowance.kind, inputs.allowance.amount, inputs.allowance.hit) == ("adds", WEEKLY_ADDS, 0)
    assert (inputs.renewal.per_period, inputs.renewal.rolls) == (WEEKLY_ADDS, False)
    assert "adds" not in [b.kind for b in inputs.budget]
    assert plan_moves(inputs).allowance == inputs.allowance


def test_the_plan_fills_the_bye_week_with_the_pickup_worth_most_in_it() -> None:
    plan = plan_moves(nfl_provider(_client()).plan_inputs("L1"))

    [made] = [m for s in plan.best.steps for m in s.moves]
    assert (made.add_id, made.drop_id) == ("qb9", "rb2")
    assert plan.best.gain == 16.0


def test_an_untouchable_is_never_planned_to_make_way() -> None:
    assert nfl_provider(_client(), untouchable=FakeUntouchable("rb2")).plan_inputs("L1").candidates == []


def test_after_the_last_regular_season_week_there_is_nothing_to_plan() -> None:
    client = _client()
    client.week = 18

    inputs = nfl_provider(client).plan_inputs("L1")

    assert (inputs.periods, inputs.candidates, inputs.allowance.amount) == ([], [], WEEKLY_ADDS)
