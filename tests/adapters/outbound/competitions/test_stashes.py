"""Tests for which free agent to hold for the fantasy playoffs: `competitions/stashes.py`."""

from thefrontoffice.adapters.outbound.competitions.stashes import BEATS_BY, CONCENTRATED, Stash, best, worth_holding


def _stash(now: float, playoffs: float, because: str = "back wk 13", pid: str = "a") -> Stash:
    return Stash(player_id=pid, now=now, playoffs=playoffs, because=because)


def test_a_projection_alone_never_makes_a_stash() -> None:
    assert not worth_holding(_stash(0.0, 20.0, because=""), bar=5.0)


def test_his_value_must_lie_in_the_playoffs() -> None:
    assert not worth_holding(_stash(10.0, 10.0 * CONCENTRATED - 0.1), bar=None)
    assert worth_holding(_stash(10.0, 10.0 * CONCENTRATED), bar=None)


def test_he_must_beat_the_bench_spot_in_the_playoffs() -> None:
    assert not worth_holding(_stash(0.0, 8.0 + BEATS_BY - 0.1), bar=8.0)
    assert worth_holding(_stash(0.0, 8.0 + BEATS_BY), bar=8.0)


def test_the_best_is_the_one_worth_most_in_the_playoffs() -> None:
    found = [_stash(0.0, 12.0, pid="a"), _stash(0.0, 14.0, pid="b"), _stash(0.0, 20.0, because="", pid="c")]

    chosen = best(found, bar=8.0)

    assert chosen is not None and chosen.player_id == "b"
    assert best([], bar=None) is None
