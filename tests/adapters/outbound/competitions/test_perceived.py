"""Tests for reading how managers saw players on a past day: `competitions/perceived.py`."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from support.stores import FakeOfferLog, FakeRankLog

from thefrontoffice.adapters.outbound.competitions.perceived import (
    APPROVED,
    COUNTER_WINDOW,
    FORGETFUL,
    LOOKBACK,
    PENDING,
    REPORT_PREFIX,
    TAKEN,
    UNRECORDED,
    Offered,
    Reported,
    keep_reports,
    kept_on,
    ranked_against,
    reported_on,
    settle,
    weeks_out,
)
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.domain.models.acceptance import Moves

MONDAY = date(2026, 12, 7)


def test_a_trades_day_reads_the_ranks_kept_that_day_or_the_latest_within_the_lookback() -> None:
    log = FakeRankLog({("466.l.1", MONDAY): {"466.p.1": [6.0]}})

    assert kept_on(log, "466.l.1", MONDAY) == {"466.p.1": [6.0]}
    assert kept_on(log, "466.l.1", MONDAY + LOOKBACK) == {"466.p.1": [6.0]}
    assert kept_on(log, "466.l.1", MONDAY + LOOKBACK + timedelta(days=1)) == {}
    assert kept_on(log, "466.l.1", MONDAY - timedelta(days=1)) == {}
    assert kept_on(log, "466.l.2", MONDAY) == {}


def test_a_value_is_placed_one_above_every_value_in_the_pool_beating_it() -> None:
    assert ranked_against(10.0, [12.0, 11.0, 9.0, 10.0]) == 3.0
    assert ranked_against(10.0, []) == 1.0


def test_a_forgetful_log_keeps_nothing() -> None:
    FORGETFUL.keep("466.l.1", MONDAY, {"466.p.1": [6.0]})
    FORGETFUL.keep_reports("espn:466.l.1", MONDAY, {"466.p.1": Reported("Out")})

    assert FORGETFUL.signals("466.l.1", MONDAY) == {}
    assert FORGETFUL.reports("espn:466.l.1", MONDAY) == {}


# ── ESPN's report, a day at a time ───────────────────────────────────────


def _report(name: str, status: str = "Out", returns: date | None = None, comment: str = "") -> InjuryReport:
    return InjuryReport(
        name=name,
        club="LAL",
        status=status,
        updated=datetime(2026, 12, 7, tzinfo=UTC),
        returns=returns,
        comment=comment,
    )


def test_todays_report_is_kept_beside_what_was_kept_earlier_today_and_written_only_on_a_change() -> None:
    log = FakeRankLog()
    keep_reports(log, "466.l.1", MONDAY, {"p1": _report("One", returns=TUESDAY, comment="Knee")})
    keep_reports(log, "466.l.1", MONDAY, {"p2": _report("Two", status="Questionable")})
    kept = log.reported[(f"{REPORT_PREFIX}466.l.1", MONDAY)]

    keep_reports(log, "466.l.1", MONDAY, {"p2": _report("Two", status="Questionable")})

    assert kept == {"p1": Reported("Out", TUESDAY, "Knee"), "p2": Reported("Questionable")}
    assert log.reported[(f"{REPORT_PREFIX}466.l.1", MONDAY)] is kept  # unchanged, so not written again


def test_a_past_day_reads_the_report_kept_that_day_or_within_the_lookback_and_none_before_any_was_kept() -> None:
    log = FakeRankLog(reported={(f"{REPORT_PREFIX}466.l.1", MONDAY): {"p1": Reported("Out")}})

    assert reported_on(log, "466.l.1", MONDAY + LOOKBACK) == {"p1": Reported("Out")}
    assert reported_on(log, "466.l.1", MONDAY - timedelta(days=1)) == {}


def test_a_report_says_he_is_out_to_its_return_or_for_as_long_as_unsaid_and_not_at_all_while_questionable() -> None:
    assert weeks_out(Reported("Out", MONDAY + timedelta(days=14)), MONDAY, 3.0) == 2.0
    assert weeks_out(Reported("Injured Reserve"), MONDAY, 3.0) == 3.0
    assert weeks_out(Reported("Out", MONDAY - timedelta(days=1)), MONDAY, 3.0) == 0.0
    assert weeks_out(Reported("Questionable", MONDAY + timedelta(days=14)), MONDAY, 3.0) == 0.0
    assert weeks_out(None, MONDAY, 3.0) is None


# ── offers turned down ───────────────────────────────────────────────────

TUESDAY = MONDAY + timedelta(days=1)
LATER = MONDAY + timedelta(days=10)


def _offer(
    key: str,
    gives: str = "a",
    asks: str = "b",
    *,
    teams: tuple[str, str] = ("t.1", "t.2"),
    status: str = PENDING,
    last_seen: date | None = None,
    stage: str = "",
) -> Offered:
    return Offered(
        key=key,
        sides=((gives,), (asks,)),
        teams=teams,
        day=MONDAY,
        status=status,
        last_seen=last_seen,
        stage=stage,
    )


def _settled(
    kept: list[Offered],
    waiting: Sequence[Offered] = (),
    completed: Sequence[Moves] = (),
    *,
    moved: dict[str, date] | None = None,
    deadline: date | None = None,
) -> dict[str, str]:
    log = FakeOfferLog({"466.l.1": kept})
    settle(log, "466.l.1", list(waiting), list(completed), today=TUESDAY, moved=moved, deadline=deadline)
    return {offer.key: offer.status for offer in log.offers("466.l.1")}


def test_an_offer_seen_waiting_is_kept_with_the_day_last_seen_and_none_is_gone_yet() -> None:
    log = FakeOfferLog()

    assert settle(log, "466.l.1", [_offer("o1", stage="proposed")], [], today=MONDAY) == []
    assert log.offers("466.l.1") == [_offer("o1", stage="proposed", last_seen=MONDAY)]


def test_an_offer_whose_players_a_completed_trade_moved_was_taken() -> None:
    assert _settled([_offer("o1")], completed=[(("b",), ("a",))]) == {"o1": TAKEN}


def test_an_offer_its_other_side_took_that_no_trade_followed_was_vetoed() -> None:
    assert _settled([_offer("o1", stage=APPROVED)]) == {"o1": "vetoed"}


def test_an_answer_the_other_way_soon_after_makes_an_offer_countered() -> None:
    counter = _offer("o2", "c", "a", teams=("t.2", "t.1"))

    assert _settled([_offer("o1", last_seen=MONDAY)], [counter]) == {"o1": "countered", "o2": PENDING}


def test_an_answer_the_other_way_long_after_or_from_a_third_team_is_no_counter() -> None:
    late = replace(_offer("o2", "c", "a", teams=("t.2", "t.1")), day=MONDAY + COUNTER_WINDOW + timedelta(days=1))
    other = _offer("o3", "c", "a", teams=("t.3", "t.1"))

    assert _settled([_offer("o1", last_seen=MONDAY)], [late, other])["o1"] == "unknown"


def test_an_offer_the_other_way_moving_none_of_its_players_is_a_second_offer_not_a_counter() -> None:
    unrelated = _offer("o2", "c", "d", teams=("t.2", "t.1"))

    assert _settled([_offer("o1", last_seen=MONDAY)], [unrelated])["o1"] == "unknown"


def test_an_offer_waiting_past_the_deadline_or_whose_player_moved_elsewhere_expired() -> None:
    assert _settled([_offer("o1")], deadline=MONDAY) == {"o1": "expired"}
    assert _settled([_offer("o1")], moved={"a": TUESDAY}) == {"o1": "expired"}
    assert _settled([_offer("o1")], moved={"a": MONDAY - timedelta(days=3)}) == {"o1": "unknown"}


def test_an_offer_gone_with_nothing_saying_how_is_unknown_never_declined() -> None:
    log = FakeOfferLog({"466.l.1": [_offer("o1")]})

    [gone] = settle(log, "466.l.1", [], [], today=LATER)

    assert gone.refusal == "unknown"


def test_an_offer_still_waiting_stays_waiting_and_one_already_gone_is_left_as_it_went() -> None:
    log = FakeOfferLog({"466.l.1": [_offer("o1", last_seen=TUESDAY), _offer("o2", status="countered")]})

    gone = settle(log, "466.l.1", [_offer("o1")], [], today=TUESDAY)

    assert [offer.key for offer in gone] == ["o2"] and log.writes == 0


def test_a_log_keeping_nothing_turns_nothing_down() -> None:
    assert settle(UNRECORDED, "466.l.1", [_offer("o1")], [], today=MONDAY) == []
    assert settle(UNRECORDED, "466.l.1", [], [], today=MONDAY) == []
