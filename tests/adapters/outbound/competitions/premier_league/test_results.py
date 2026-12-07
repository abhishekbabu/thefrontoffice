"""Tests for the gameweeks finished as a mini-league holds them: `premier_league/results.py`, through the port."""

from dataclasses import replace

from support.fpl import BENCH_IDS, ENTRY_ID, H2H_LEAGUE_ID, LEAGUE_ID, STARTING_IDS, FakeFPL
from support.stores import FakeProjectionLog, FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.premier_league.fpl import FPLProvider
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import GameweekResult, H2HMatch, LiveStat, TableRow

RIVAL = 99
TABLE = [
    TableRow(rank=1, entry=RIVAL, entry_name="Rival FC", manager="R", total=6),
    TableRow(rank=2, entry=ENTRY_ID, entry_name="Front Office FC", manager="A", total=3),
]
WINGER = 15
"""A forward on the bench; the starting defender `SPARE` is who he would have replaced."""
SPARE = 7


def live(**overrides: int) -> dict[int, LiveStat]:
    """Every player of the fifteen on 2 points, a starter's spare defender on none, unless `overrides` say."""
    points = dict.fromkeys([*STARTING_IDS, *BENCH_IDS], 2) | {SPARE: 0} | {int(k[1:]): v for k, v in overrides.items()}
    return {pid: LiveStat(points=p, minutes=90 if p else 0) for pid, p in points.items()}


def provider(client: FakeFPL) -> FPLProvider:
    return FPLProvider(ENTRY_ID, client=client, untouchable=FakeUntouchable(), pregame=FakeProjectionLog())


def test_a_head_to_head_league_scores_each_tie_as_it_was_decided() -> None:
    client = FakeFPL(finished=2, standings=TABLE)
    client.h2h_seasons = {
        ENTRY_ID: {1: H2HMatch(RIVAL, "Rival FC", 50, 60), 2: H2HMatch(RIVAL, "Rival FC", 70, 40)},
        RIVAL: {1: H2HMatch(ENTRY_ID, "Front Office FC", 60, 50), 2: H2HMatch(ENTRY_ID, "Front Office FC", 40, 70)},
    }

    found = provider(client).season_results(H2H_LEAGUE_ID)

    assert [w.week for w in found.weeks] == [1, 2]
    mine = next(s for s in found.weeks[0].scores if s.team_id == str(ENTRY_ID))
    assert (mine.points, mine.opponent) == (50, str(RIVAL))
    assert found.names[str(RIVAL)] == "Rival FC" and found.mine == str(ENTRY_ID)


def test_a_classic_league_scores_each_gameweek_net_of_hits_against_nobody() -> None:
    client = FakeFPL(finished=1, standings=TABLE)
    client.histories = {
        ENTRY_ID: [GameweekResult(event=1, points=64, transfers_made=2, transfers_cost=4)],
        RIVAL: [GameweekResult(event=1, points=55, transfers_made=0, transfers_cost=0)],
    }

    found = provider(client).season_results(LEAGUE_ID)

    scores = {s.team_id: s for s in found.weeks[0].scores}
    assert scores[str(ENTRY_ID)].points == 60
    assert scores[str(ENTRY_ID)].opponent == ""


def test_your_eleven_is_set_against_the_best_legal_one_of_the_fifteen() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p15=10, p8=12)})

    found = provider(client).season_results(LEAGUE_ID)

    assert found.lineups is not None
    (eleven,) = found.lineups
    assert eleven.best - eleven.scored == 10
    assert [(b.player_id, b.lost) for b in eleven.benched] == [(str(WINGER), 10)]


def test_a_player_the_game_brought_on_was_not_left_on_the_bench() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p15=10, p8=12)})
    client.squads = {1: replace(client.squad, gameweek=1, automatic_subs=((WINGER, SPARE),))}

    (eleven,) = provider(client).season_results(LEAGUE_ID).lineups or ()

    assert eleven.scored == eleven.best and eleven.benched == ()


def test_a_bench_boost_left_nobody_on_the_bench() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p15=10, p8=12)})
    client.squads = {1: replace(client.squad, gameweek=1, active_chip="bboost")}

    (eleven,) = provider(client).season_results(LEAGUE_ID).lineups or ()

    assert eleven.benched == ()


CAPTAIN, VICE = 8, 3
"""The fixture squad's armbands."""


def test_an_armband_on_a_lesser_scorer_than_the_best_elevens_best_is_counted_against_you() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p13=9)})

    (eleven,) = provider(client).season_results(LEAGUE_ID).lineups or ()
    (row,) = [b for b in eleven.benched if b.armband]

    assert (row.player_id, row.lost) == ("13", 7)  # 9 against the captain's 2


def test_a_triple_captain_counts_the_armband_twice_over() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p13=9)})
    client.squads = {
        1: replace(
            client.squad,
            gameweek=1,
            picks=[replace(p, multiplier=3) if p.is_captain else p for p in client.squad.picks],
        )
    }

    (eleven,) = provider(client).season_results(LEAGUE_ID).lineups or ()

    assert [b.lost for b in eleven.benched if b.armband] == [14]


def test_the_vice_wears_the_armband_where_the_captain_did_not_play() -> None:
    client = FakeFPL(finished=1, standings=TABLE, results={1: live(p8=0, p3=9, p13=9)})

    (eleven,) = provider(client).season_results(LEAGUE_ID).lineups or ()

    assert [b for b in eleven.benched if b.armband] == []


def test_elevens_that_would_not_load_leave_the_lineups_out() -> None:
    client = FakeFPL(finished=1, standings=TABLE, squad_error=FPLAPIError("no picks"))

    found = provider(client).season_results(LEAGUE_ID)

    assert found.lineups is None


def test_before_any_gameweek_is_finished_there_is_nothing_to_read() -> None:
    found = provider(FakeFPL(finished=0, standings=TABLE)).season_results(LEAGUE_ID)

    assert found.weeks == () and found.lineups == ()


def test_the_overall_standing_is_no_league_to_compare_within() -> None:
    found = provider(FakeFPL(finished=3)).season_results("314159")

    assert found.weeks == () and found.names == {}
