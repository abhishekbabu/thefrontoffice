"""Tests for the log of suggested moves the manager made: `application/decisions.py`."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from support.stores import FakeMoveStore

from thefrontoffice.application.decisions import KEPT, DecisionLog, log_scope, made, suggested, with_outcomes
from thefrontoffice.domain.errors import FrontOfficeError, PlatformUnavailableError
from thefrontoffice.domain.models import (
    Action,
    ActionKind,
    LoggedMove,
    MovedPlayer,
    MovePlayer,
    Side,
    Spot,
    Stat,
    TaskVerdict,
)

MONDAY = datetime(2026, 12, 7, 12, tzinfo=UTC)


def _side(lineup: Sequence[str], bench: Sequence[str] = ()) -> Side:
    def row(pid: str) -> Spot:
        return Spot(player_id=pid, player=pid.upper(), detail="", value="")

    return Side(name="Mine", lineup=[row(p) for p in lineup], bench=[row(p) for p in bench])


SWAP = Action(
    kind="lineup", urgency="soon", title="Start B over A", reason="+4", key="swap:b:a", player_id="b", replaces="a"
)
ADD = Action(
    kind="waiver",
    urgency="now",
    title="Add F, drop C",
    reason="Role grew",
    key="add:f",
    player_id="f",
    replaces="a",
    drop="c",
    players=[MovePlayer(side="in", player_id="f", name="Free Agent", position="RB", team="NYJ", held="free agent")],
)
BEFORE = _side(["a"], ["b", "c"])


class _Clock:
    def __init__(self) -> None:
        self.now = MONDAY

    def __call__(self) -> datetime:
        return self.now


def _log(store: FakeMoveStore | None = None) -> tuple[DecisionLog, FakeMoveStore, _Clock]:
    store = store or FakeMoveStore()
    clock = _Clock()
    return DecisionLog(store, clock), store, clock


# ── reading a roster ────────────────────────────────────────────────────


def test_a_lineup_move_is_made_once_its_player_starts_and_the_other_does_not() -> None:
    move = suggested(SWAP, BEFORE, MONDAY)

    assert move is not None
    assert not made(move, BEFORE)
    assert made(move, _side(["b"], ["a", "c"]))


def test_an_add_is_made_once_he_is_held_and_the_drop_is_gone_wherever_the_starter_sits() -> None:
    move = suggested(ADD, BEFORE, MONDAY)

    assert move is not None
    assert [p.player_id for p in move.out] == ["c"]
    assert not made(move, _side(["a"], ["b", "c", "f"]))
    assert made(move, _side(["a"], ["b", "f"]))


def test_an_add_keeps_what_it_was_for_and_the_categories_it_was_to_swing() -> None:
    streamer = ADD.model_copy(update={"pickup": "streamer", "swings": ["BLK", "ST"]})

    move = suggested(streamer, BEFORE, MONDAY)

    assert move is not None and (move.pickup, move.swings) == ("streamer", ["BLK", "ST"])


def test_a_move_no_roster_shows_is_not_watched() -> None:
    def action(kind: ActionKind, player: str = "x") -> Action:
        return Action(kind=kind, urgency="soon", title="t", reason="r", key="k", player_id=player)

    assert suggested(action("trade"), BEFORE, MONDAY) is None
    assert suggested(action("chip"), BEFORE, MONDAY) is None
    assert suggested(action("lineup", player=""), BEFORE, MONDAY) is None


def test_a_suggestion_names_its_players_from_the_roster_and_the_items_own_rows() -> None:
    move = suggested(ADD, BEFORE, MONDAY)

    assert move is not None
    assert ([p.name for p in move.into], [p.name for p in move.out]) == (["Free Agent"], ["C"])


# ── the log over successive reads ───────────────────────────────────────


def test_a_move_suggested_then_made_is_logged_with_its_reasoning_then_and_its_round() -> None:
    judged = SWAP.model_copy(update={"verdict": TaskVerdict(task="T1", decision="AGREE", reason="Clear upgrade.")})
    log, _, clock = _log()

    log.observe("nfl-sleeper", "L1", [judged], BEFORE, 13)
    clock.now = MONDAY + timedelta(days=1)
    log.observe("nfl-sleeper", "L1", [], _side(["b"], ["a", "c"]), 13)

    [move] = log.made("nfl-sleeper", "L1")
    assert (move.key, move.reason, move.week, move.made_at, move.suggested_at) == (
        SWAP.key,
        "+4",
        13,
        clock.now,
        MONDAY,
    )
    assert move.verdict is not None and move.verdict.decision == "AGREE"


def test_a_suggestion_keeps_when_it_was_first_made_and_how_it_read_last() -> None:
    log, store, clock = _log()

    log.observe("nfl-sleeper", "L1", [SWAP], BEFORE, 13)
    clock.now = MONDAY + timedelta(hours=3)
    log.observe("nfl-sleeper", "L1", [SWAP.model_copy(update={"reason": "+6"})], BEFORE, 13)

    [pending] = store.moves(log_scope("nfl-sleeper", "L1"))
    assert (pending.suggested_at, pending.reason, pending.made_at) == (MONDAY, "+6", None)


def test_a_suggestion_that_leaves_the_list_unmade_is_let_go() -> None:
    log, store, _ = _log()

    log.observe("nfl-sleeper", "L1", [SWAP], BEFORE, 13)
    log.observe("nfl-sleeper", "L1", [], BEFORE, 13)

    assert store.moves(log_scope("nfl-sleeper", "L1")) == []
    assert log.made("nfl-sleeper", "L1") == []


def test_an_add_made_is_named_as_the_roster_now_names_him() -> None:
    nameless = ADD.model_copy(update={"players": []})
    log, _, _ = _log()

    log.observe("nfl-sleeper", "L1", [nameless], BEFORE, 13)
    log.observe("nfl-sleeper", "L1", [], _side(["a"], ["b", "f"]), 13)

    [move] = log.made("nfl-sleeper", "L1")
    assert [p.name for p in move.into] == ["F"]


def test_the_log_keeps_the_newest_made_moves_and_lists_them_newest_first() -> None:
    store = FakeMoveStore()
    old = [
        LoggedMove(
            key=f"k{i}",
            kind="lineup",
            title=f"T{i}",
            reason="",
            suggested_at=MONDAY,
            made_at=MONDAY + timedelta(minutes=i),
        )
        for i in range(KEPT)
    ]
    store.save(log_scope("nfl-sleeper", "L1"), old)
    log, _, clock = _log(store)
    clock.now = MONDAY + timedelta(days=1)

    log.observe("nfl-sleeper", "L1", [SWAP], BEFORE, 13)
    log.observe("nfl-sleeper", "L1", [], _side(["b"], ["a"]), 13)

    keys = [move.key for move in log.made("nfl-sleeper", "L1")]
    assert (len(keys), keys[0], "k0" in keys) == (KEPT, SWAP.key, False)


class _Broken(FakeMoveStore):
    def moves(self, scope: str) -> list[LoggedMove]:
        raise PlatformUnavailableError("disk")


def test_a_log_that_cannot_be_kept_leaves_the_week_alone() -> None:
    DecisionLog(_Broken()).observe("nfl-sleeper", "L1", [SWAP], BEFORE, 13)


# ── how each move went ──────────────────────────────────────────────────


class _Scores:
    def __init__(self, error: FrontOfficeError | None = None) -> None:
        self.error = error
        self.asked: list[tuple[list[str], int]] = []

    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        self.asked.append((list(player_ids), week))
        if self.error:
            raise self.error
        return {"b": Stat(label="Since", value="30.0 pts in 2 games")}


def _logged(key: str, week: int | None) -> LoggedMove:
    return LoggedMove(
        key=key,
        kind="lineup",
        title="t",
        reason="r",
        into=[MovedPlayer(player_id="b", name="B")],
        out=[MovedPlayer(player_id="a", name="A")],
        suggested_at=MONDAY,
        made_at=MONDAY,
        week=week,
    )


def test_each_move_carries_what_its_players_scored_since_its_round_read_once_a_round() -> None:
    scores = _Scores()

    moved = with_outcomes([_logged("x", 13), _logged("y", 13), _logged("z", None)], scores, "L1")

    assert scores.asked == [(["a", "b"], 13)]
    assert [(s.label, s.value) for s in moved[0].outcome] == [("In · B", "30.0 pts in 2 games")]
    assert moved[2].outcome == []


def test_a_round_that_cannot_be_read_leaves_its_moves_without_how_they_went() -> None:
    moved = with_outcomes([_logged("x", 13)], _Scores(PlatformUnavailableError("Sleeper")), "L1")

    assert moved[0].outcome == []
