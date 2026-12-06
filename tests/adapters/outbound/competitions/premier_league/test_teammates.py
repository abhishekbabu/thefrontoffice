"""Tests for whose absence an FPL player's points hang on: `premier_league/teammates.py`."""

from dataclasses import replace

from support.fpl import LEAGUE_ID, SQUAD_PLAYERS, FakeFPL, game, player, provider

from thefrontoffice.adapters.outbound.competitions.premier_league import teammates
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import Fixture, Player, PlayerGame

OPPONENTS = ("LIV", "MCI", "TOT", "CHE")

SEASON = [
    Fixture(event=week, home="ARS", away=rival, home_difficulty=3, away_difficulty=3, finished=True)
    for week, rival in enumerate(OPPONENTS, start=1)
] + [Fixture(event=5, home="ARS", away="NEW", home_difficulty=3, away_difficulty=3)]
"""Arsenal's four finished matches, all at home, and one still to play."""


def _log(*points_minutes: tuple[int, int]) -> list[PlayerGame]:
    """A match a gameweek from the first, each (points, minutes); a nought with no minutes is a match missed."""
    return [
        game(week, points, minutes=minutes, opponent=rival)
        for week, (rival, (points, minutes)) in enumerate(zip(OPPONENTS, points_minutes, strict=False), start=1)
    ]


def _mid(pid: int, *, starts: int = 4, status: str = "a", news: str = "") -> Player:
    """An Arsenal midfielder who has started `starts` of its four matches."""
    return replace(player(pid, "MID", 5.0, team="ARS", status=status, news=news), starts=starts)


ME = _mid(9, starts=4)
OUT = _mid(8, status="i", news="Hamstring injury - Expected back 28 Nov")

MY_LOG = _log((2, 90), (3, 90), (8, 90), (10, 90))
HIS_LOG = _log((6, 90), (5, 90), (0, 0), (0, 0))


def _fake(*players: Player, games: dict[int, list[PlayerGame]] | None = None, finished: int = 4) -> FakeFPL:
    return FakeFPL(
        players={p.id: p for p in (ME, *players)},
        season_fixtures=SEASON,
        games=games if games is not None else {9: MY_LOG, 8: HIS_LOG},
        finished=finished,
    )


def test_a_regular_out_now_boosts_the_player_who_scored_more_without_him() -> None:
    roles = teammates.read(_fake(OUT), [ME])

    [role] = roles.dependences(ME)

    assert (role.direction, role.back, role.without, role.games, role.alongside, role.alongside_games) == (
        "boosted",
        False,
        9.0,
        2,
        2.5,
        2,
    )
    [mate] = role.teammates
    assert (mate.player_id, mate.status, mate.position) == ("8", "O", "MID")
    assert mate.expected_return is not None and mate.expected_return.source == "FPL"


def test_a_fit_regular_who_sat_out_lately_is_one_he_is_behind() -> None:
    rested = _mid(8)
    roles = teammates.read(_fake(rested, games={9: MY_LOG, 8: _log((6, 90), (5, 90), (7, 90), (0, 0))}), [ME])

    [role] = roles.dependences(ME)

    assert (role.direction, role.back, role.games, role.alongside_games) == ("behind", True, 1, 3)


def test_a_few_minutes_off_the_bench_is_a_match_missed() -> None:
    cameo = _log((6, 90), (5, 90), (1, 12), (0, 0))

    [role] = teammates.read(_fake(OUT, games={9: MY_LOG, 8: cameo}), [ME]).dependences(ME)

    assert role.games == 2


def test_only_a_regular_at_his_position_out_or_lately_absent_is_weighed() -> None:
    """A squad player, a fit everpresent, and a hurt regular at another position say nothing of his role."""
    rotated = _mid(7, starts=1, status="i")
    everpresent = _mid(6)
    keeper = replace(player(5, "GKP", 4.0, team="ARS", status="i"), starts=4)
    full = _log(*[(5, 90)] * 4)
    roles = teammates.read(
        _fake(rotated, everpresent, keeper, games={9: MY_LOG, 7: HIS_LOG, 6: full, 5: HIS_LOG}), [ME]
    )

    assert roles.dependences(ME) == []
    assert roles.dependence(ME) is None


def test_the_logs_read_are_the_squads_and_its_clubs_regulars_kept_under_the_last_gameweek_over() -> None:
    elsewhere = replace(player(20, "MID", 5.0, team="LIV"), starts=4)
    fake = _fake(OUT, _mid(7, starts=1), elsewhere)

    teammates.read(fake, [ME])

    assert (sorted(fake.summary_requests[0]), fake.summaries_through) == ([8, 9], [4])


def test_before_a_gameweek_is_over_or_without_the_season_nothing_is_read() -> None:
    early = _fake(OUT, finished=0)
    assert teammates.read(early, [ME]).dependences(ME) == []
    assert early.summary_requests == []

    broken = FakeFPL(players={9: ME, 8: OUT}, season_fixtures_error=FPLAPIError("down"), finished=4)
    assert teammates.read(broken, [ME]).dependences(ME) == []


def test_a_match_not_yet_over_or_never_placed_counts_for_nothing() -> None:
    found = teammates.matches(SEASON)
    rows = [game(5, 9, opponent="NEW"), game(1, 4, opponent="BUR"), game(1, 2, opponent="LIV")]

    assert [(o.game, o.team, o.points) for o in teammates.outings(rows, found)] == [(0, "ARS", 2)]
    assert found.played["ARS"] == 4


def test_a_status_reads_short() -> None:
    assert [
        teammates.short_status(p)
        for p in (
            player(1, "MID", 1.0, status="s"),
            player(1, "MID", 1.0, status="i"),
            player(1, "MID", 1.0, status="d", chance_of_playing=75),
            player(1, "MID", 1.0),
        )
    ] == ["S", "O", "75%", ""]


def test_the_squad_rows_and_the_drawer_carry_whose_absence_matters() -> None:
    squad = {**SQUAD_PLAYERS, 9: ME, 8: OUT}
    fpl = provider(players=squad, season_fixtures=SEASON, games={9: MY_LOG, 8: HIS_LOG}, finished=4)

    rows = {row.player_id: row for row in fpl.roster(LEAGUE_ID)}
    detail = fpl.player(LEAGUE_ID, "9")

    assert rows["9"].dependence is not None and rows["9"].dependence.teammates[0].player_id == "8"
    assert rows["9"].dependences == [rows["9"].dependence]
    assert rows["3"].dependence is None
    assert [d.teammates[0].player_id for d in detail.dependences] == ["8"]
