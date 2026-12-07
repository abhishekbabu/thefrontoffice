"""Tests for replaying a league's finished weeks once each: `application/replays.py`."""

from collections.abc import Mapping, Sequence

from support.simulation import outcome
from support.stores import FakeReplayStore

from thefrontoffice.application.replays import Replays, replay_scope
from thefrontoffice.domain.models import MatchupInput, PlayedMatchup

KEY = "nfl-sleeper"


class _League:
    """A league whose finished weeks each hold one matchup: you well ahead, and won."""

    def __init__(self, weeks: list[int]) -> None:
        self.weeks = weeks
        self.rebuilt: list[int] = []

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        return None

    def played_weeks(self, league_id: str) -> list[int]:
        return list(self.weeks)

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        self.rebuilt.append(week)
        matchup = MatchupInput(mine=(outcome("a", 20, 30, 40),), theirs=(outcome("b", 0, 5, 10),), seed=week)
        return [PlayedMatchup(week=week, matchup=matchup, mine=31.0, theirs=6.0)]


def test_each_finished_week_is_replayed_once_and_kept() -> None:
    store, league = FakeReplayStore(), _League([2, 3])
    replays = Replays(store, league, KEY)

    first = replays.calibration("L1")
    league.weeks = [2, 3, 4]
    second = replays.calibration("L1")

    assert league.rebuilt == [2, 3, 4]
    assert [w.week for w in store.weeks(replay_scope(KEY, "L1"))] == [2, 3, 4]
    assert first is not None and second is not None
    assert (first.matchups, second.matchups) == (2, 3)
    assert second.buckets[-1].won == 1.0 and second.buckets[-1].predicted > 0.9


def test_a_league_with_no_week_to_rebuild_has_no_replay() -> None:
    assert Replays(FakeReplayStore(), _League([]), KEY).calibration("L1") is None
