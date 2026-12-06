"""Tests for keeping each game's projected line as first read before tip-off: `nba/pregame.py`."""

from datetime import UTC, date, datetime

from support.stores import FakeGameProjectionLog

from thefrontoffice.adapters.outbound.competitions.nba.pregame import Kept, pairs, record
from thefrontoffice.adapters.outbound.platforms.sleeper.types import GameProjection, NBAGameLog

TODAY = date(2026, 12, 5)
NOW = datetime(2026, 12, 5, 20, tzinfo=UTC)


def _row(pid: str, day: date, pts: float = 20.0, team: str = "LAL") -> GameProjection:
    return GameProjection(
        player_id=pid, name=pid, team=team, opponent="BOS", date=day.isoformat(), stats={"pts": pts} if pts else {}
    )


def _game(pid: str, day: date, pts: float) -> NBAGameLog:
    return NBAGameLog(player_id=pid, date=day.isoformat(), opponent="BOS", stats={"pts": pts})


def test_a_game_yet_to_tip_off_is_kept_with_when_it_was_read() -> None:
    log = FakeGameProjectionLog()

    record(log, [_row("a", date(2026, 12, 6)), _row("b", TODAY)], TODAY, {"LAL"}, NOW)

    assert log.day(date(2026, 12, 6)) == {"a": Kept({"pts": 20.0}, NOW)}
    assert set(log.day(TODAY)) == {"b"}


def test_a_game_under_way_played_or_projected_nothing_is_not_kept() -> None:
    log = FakeGameProjectionLog()

    rows = [_row("a", TODAY, team="BOS"), _row("b", date(2026, 12, 4)), _row("c", date(2026, 12, 6), pts=0)]
    record(log, rows, TODAY, {"LAL"}, NOW)

    assert log.days == {}


def test_the_first_read_before_a_game_is_the_one_kept() -> None:
    later = datetime(2026, 12, 5, 23, tzinfo=UTC)
    log = FakeGameProjectionLog()

    record(log, [_row("a", date(2026, 12, 6), pts=20.0)], TODAY, set(), NOW)
    record(log, [_row("a", date(2026, 12, 6), pts=12.0)], TODAY, set(), later)

    assert log.day(date(2026, 12, 6)) == {"a": Kept({"pts": 20.0}, NOW)}
    assert log.writes == 1


def test_each_game_played_is_set_beside_the_line_kept_for_it_oldest_first() -> None:
    first, second, unkept = date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 4)
    log = FakeGameProjectionLog({first: {"a": Kept({"pts": 20.0}, NOW)}, second: {"a": Kept({"pts": 18.0}, NOW)}})
    games = [_game("a", unkept, 30.0), _game("a", second, 9.0), _game("a", first, 25.0)]

    assert pairs(log, games, lambda line: line.get("PTS")) == [(25.0, 20.0), (9.0, 18.0)]


def test_a_game_its_valuer_cannot_read_is_left_out() -> None:
    log = FakeGameProjectionLog({TODAY: {"a": Kept({"pts": 20.0}, NOW)}})

    assert pairs(log, [_game("a", TODAY, 25.0)], lambda line: None) == []
