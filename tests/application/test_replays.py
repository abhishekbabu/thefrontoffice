"""Tests for replaying a league's finished weeks once each: `application/replays.py`."""

from collections.abc import Mapping, Sequence

from support.simulation import outcome
from support.stores import FakeReplayStore

from thefrontoffice.application.replays import Replays, replay_scope
from thefrontoffice.domain.models import CategoryMatchup, MatchupInput, PlayedMatchup, ScoredCategory, StatLines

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
        rival = MatchupInput(mine=(outcome("c", 0, 5, 10),), theirs=(outcome("d", 20, 30, 40),), seed=week)
        return [
            PlayedMatchup(week=week, matchup=matchup, mine=31.0, theirs=6.0, yours=True),
            PlayedMatchup(week=week, matchup=rival, mine=4.0, theirs=29.0),
        ]


def test_each_finished_week_is_replayed_once_and_kept() -> None:
    store, league = FakeReplayStore(), _League([2, 3])
    replays = Replays(store, league, KEY)

    first = replays.weeks("L1")
    league.weeks = [2, 3, 4]
    second = replays.weeks("L1")

    assert league.rebuilt == [2, 3, 4]
    assert [w.week for w in store.weeks(replay_scope(KEY, "L1"))] == [2, 3, 4]
    assert first is not None and second is not None
    assert [w.week for w in first] == [2, 3] and [w.week for w in second] == [2, 3, 4]
    assert all(len(w.calls) == 2 for w in second)


def test_your_matchup_is_kept_apart_as_a_settled_replay() -> None:
    [week] = Replays(FakeReplayStore(), _League([2]), KEY).weeks("L1") or []

    assert week.yours is not None
    assert (week.yours.week, week.yours.result, week.yours.replayed, week.yours.begun) == (2, 1.0, True, False)
    assert week.yours.win > 0.9


def test_a_league_with_no_week_to_rebuild_has_no_replay() -> None:
    assert Replays(FakeReplayStore(), _League([]), KEY).weeks("L1") is None


class _Categories(_League):
    """A category week: yours well ahead in points, behind in boards, and the boards' result already read."""

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        scored = (ScoredCategory(name="PTS", made="pts"), ScoredCategory(name="REB", made="reb"))
        mine = (StatLines("a", ((30.0, 2.0),), 3),)
        theirs = (StatLines("b", ((10.0, 12.0),), 3),)
        week_of = CategoryMatchup(
            stats=("pts", "reb"), categories=scored, mine=mine, theirs=theirs, board_mine=(), board_theirs=()
        )
        matchup = MatchupInput(mine=(), theirs=(), categories=week_of, seed=week)
        return [
            PlayedMatchup(
                week=week,
                matchup=matchup,
                mine=1,
                theirs=1,
                yours=True,
                categories={"PTS": 1.0, "REB": 0.0, "AST": 1.0},
            )
        ]


def test_a_category_weeks_replay_carries_each_categorys_chance_and_result() -> None:
    [week] = Replays(FakeReplayStore(), _Categories([2]), KEY).weeks("L1") or []

    assert week.yours is not None
    assert week.yours.categories == {"PTS": 1.0, "REB": 0.0}
    assert week.yours.category_results == {"PTS": 1.0, "REB": 0.0}
    assert week.yours.result == 0.5
