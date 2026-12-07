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


def test_each_week_reads_its_defenses_as_they_stood_entering_it_and_a_later_week_as_of_the_latest_played() -> None:
    """Week 1: Miami gives backs 20, Kansas City 10. Week 2: Kansas City gives 50. So entering week 2 Miami is the
    softer, entering week 3 Kansas City; week 4 is after the next to be played and reads week 2's ranks, saying so."""
    lines = [
        game_line("m1", 1, position="RB", team="NE", opponent="MIA", pts_ppr=20.0),
        game_line("k1", 1, position="RB", team="LV", opponent="KC", pts_ppr=10.0),
        game_line("k2", 2, position="RB", team="LV", opponent="KC", pts_ppr=50.0),
    ]
    schedule = [sched(w, f"2026-09-{10 + w:02d}", "KC", "BUF") for w in (2, 3, 4)]
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=[], starter_ids=[])
    state = week_of(LEAGUE, roster, [], {}, week=2, lines=lines)

    found = grid.grid(state, _schedule(schedule), 2)
    buf = next(r for r in found.rows if r.club == "BUF")
    ranks = [[(s.rank, s.detail) for s in week[0].strength if s.position == "RB"] for week in buf.games[:3]]

    assert [r[0][0] for r in ranks] == [2, 1, 1]
    assert ranks[2][0][1].endswith("rank as of W2")
    assert not ranks[1][0][1].endswith("rank as of W2")
    assert "as of W2" in found.note


def test_each_week_marks_its_own_fantasy_opponent_and_the_clubs_they_hold() -> None:
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["b1"], starter_ids=[])
    rival = SleeperRoster(roster_id=2, owner_id="rival", player_ids=["m1", "m2"], starter_ids=[])
    players = {
        "b1": PlayerMeta(player_id="b1", name="Bill", position="RB", team="BUF"),
        "m1": PlayerMeta(player_id="m1", name="Mo", position="RB", team="MIA"),
        "m2": PlayerMeta(player_id="m2", name="Max", position="WR", team="MIA"),
    }
    state = week_of(LEAGUE, roster, [], players, week=13, lines=LINES)

    found = grid.grid(state, _schedule(), 13, {15: rival})
    by_week = {p.key: p for p in found.periods}

    assert by_week["15"].against == {"MIA": 2}
    assert by_week["15"].facing
    assert (by_week["13"].facing, by_week["13"].against) == ("", {})
    # Your own players stay on the row; an opponent's are the week's.
    buf = next(r for r in found.rows if r.club == "BUF")
    assert (buf.yours, buf.theirs) == (1, 0)
