"""Tests for the NFL's schedule grid: `nfl/grid.py`."""

from collections.abc import Sequence

from support.nfl import SLEEPER_USER_ID, game_line, sched, week_of

from thefrontoffice.adapters.outbound.competitions.nfl import grid
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game
from thefrontoffice.adapters.outbound.platforms.sleeper.types import PlayerMeta, SleeperLeague, SleeperRoster
from thefrontoffice.domain.models import ScheduleGrid

LEAGUE = SleeperLeague(
    league_id="L1",
    name="Sunday Money",
    season="2026",
    total_rosters=4,
    scoring_format="pts_ppr",
    roster_positions=["QB", "RB", "RB", "WR", "FLEX", "K", "DEF", "BN"],
    playoff_week_start=15,
    playoff_teams=4,
)
"""Two one-week rounds from week 15: the season ends in week 16."""

SCHEDULE = [
    sched(13, "2026-12-06", "BUF", "NYJ"),
    sched(14, "2026-12-13", "KC", "MIA"),
    sched(15, "2026-12-20", "MIA", "BUF"),
    sched(16, "2026-12-27", "BUF", "KC"),
    sched(17, "2027-01-03", "NYJ", "BUF"),
]
"""Buffalo at home in 13, on bye in 14, away in 15 and home in 16; week 17 is past the league's final."""

LINES = [
    # Miami gives running backs 20 a game, Kansas City 10, the Jets 5.
    *(game_line(f"m{w}", w, position="RB", team="NE", opponent="MIA", pts_ppr=20.0) for w in (1, 2)),
    *(game_line(f"k{w}", w, position="RB", team="LV", opponent="KC", pts_ppr=10.0) for w in (1, 2)),
    *(game_line(f"j{w}", w, position="RB", team="DEN", opponent="NYJ", pts_ppr=5.0) for w in (1, 2)),
]


def _schedule(games: Sequence[Game] = SCHEDULE) -> dict[int, list[Game]]:
    by_week: dict[int, list[Game]] = {}
    for game in games:
        by_week.setdefault(game.week, []).append(game)
    return by_week


def _grid(start: int = 13, schedule: Sequence[Game] = SCHEDULE) -> ScheduleGrid:
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["b1", "k1"], starter_ids=[])
    players = {
        "b1": PlayerMeta(player_id="b1", name="Bill", position="RB", team="BUF"),
        "k1": PlayerMeta(player_id="k1", name="Kay", position="WR", team="KC"),
    }
    state = week_of(LEAGUE, roster, [], players, week=start, lines=LINES)
    return grid.grid(state, _schedule(schedule), start)


def test_a_column_per_week_from_the_one_asked_through_the_fantasy_final_its_playoff_weeks_marked() -> None:
    found = _grid()

    assert [(p.key, p.label, p.mark) for p in found.periods] == [
        ("13", "W13", ""),
        ("14", "W14", ""),
        ("15", "W15", "playoffs"),
        ("16", "W16", "playoffs"),
    ]
    assert (found.period, found.numbered, found.idle) == ("week", True, "bye")


def test_a_clubs_row_carries_each_weeks_game_a_bye_as_none_and_counts_its_byes() -> None:
    buf = next(r for r in _grid().rows if r.club == "BUF")

    assert [[(g.opponent, g.home) for g in week] for week in buf.games] == [
        [("NYJ", True)],
        [],
        [("MIA", False)],
        [("KC", True)],
    ]
    assert buf.figures == {"Bye": 1}
    assert (buf.yours, buf.theirs) == (1, 0)


def test_a_week_the_schedule_does_not_list_yet_is_not_a_bye() -> None:
    buf = next(r for r in _grid(schedule=SCHEDULE[:2]).rows if r.club == "BUF")

    # Week 14 lists Kansas City's game and not Buffalo's: one bye. Weeks 15 and 16 list nothing yet.
    assert buf.figures == {"Bye": 1}


def test_each_opponent_is_ranked_against_the_positions_the_league_starts_and_the_run_read_from_the_playoffs() -> None:
    found = _grid()
    buf = next(r for r in found.rows if r.club == "BUF")

    assert found.positions == ["QB", "RB", "WR"]
    # In week 15 Buffalo is at Miami, the softest defense against running backs of the three.
    [at_miami] = buf.games[2]
    assert [(s.position, s.rank) for s in at_miami.strength if s.position == "RB"] == [("RB", 1)]
    assert buf.run is not None


def test_the_positions_read_are_the_lineups_own_less_flex_kickers_and_defenses() -> None:
    assert grid.positions(["QB", "RB", "RB", "WR", "TE", "FLEX", "SUPER_FLEX", "K", "DEF", "BN"]) == [
        "QB",
        "RB",
        "WR",
        "TE",
    ]
