"""A basketball day played without whoever was out hurt, against it had they played: `nba/absences.py`."""

from datetime import date

from support.nba import make_player

from thefrontoffice.adapters.outbound.competitions.nba import absences
from thefrontoffice.adapters.outbound.competitions.nba.day import Counted, Hurt
from thefrontoffice.adapters.outbound.competitions.nba.rules import amount
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLine, YahooPlayer

ON = date(2026, 11, 25)
LAKERS = [ScheduledGame(week=0, date=ON.isoformat(), home="LAL", away="BOS")]
SAT = {"12": "0", "15": "0"}
"""No figure: a game he never checked into."""


def points(line: Counted) -> float:
    return amount(line.points)


def out(
    roster: list[YahooPlayer],
    statuses: dict[str, str] | None = None,
    injuries: dict[str, list[Hurt]] | None = None,
    minutes: dict[str, float] | None = None,
) -> set[str]:
    return absences.out_hurt(roster, LAKERS, statuses or {}, injuries or {}, ON, minutes or {})


def test_a_player_in_an_injured_slot_whose_club_played_without_him_was_out_hurt() -> None:
    hurt = make_player("Jackson", key="j", selected_position="IL", stats=SAT)

    assert out([hurt]) == {"j"}


def test_nobody_is_out_hurt_on_a_night_his_club_has_no_game() -> None:
    hurt = make_player("Jackson", key="j", team="MEM", selected_position="IL", stats=SAT)

    assert out([hurt]) == set()


def test_a_player_who_took_the_floor_was_not_out_whatever_his_slot() -> None:
    scored = make_player("Jackson", key="j", selected_position="IL", stats={"12": "12"})
    scoreless = make_player("Holmgren", key="h", selected_position="IL", stats=SAT)

    assert out([scored, scoreless], minutes={"h": 14.0}) == set()


def test_a_status_kept_for_the_day_or_an_injury_reported_over_it_marks_a_bench_player_out() -> None:
    doubtful = make_player("Gobert", key="g", selected_position="BN", stats=SAT)
    reported = make_player("Holmgren", key="h", selected_position="PF", stats=SAT)
    rested = make_player("Irving", key="i", selected_position="PG", stats=SAT)
    scratched = make_player("Kennard", key="k", selected_position="BN", stats=SAT)
    injuries = {
        "h": [Hurt("Back, strain", date(2026, 11, 20), date(2026, 11, 26))],
        "i": [Hurt("Rest", ON, ON, rest=True)],
    }

    found = out([doubtful, reported, rested, scratched], statuses={"g": "O"}, injuries=injuries)

    assert found == {"g", "h"}


def test_a_healthy_day_seats_him_over_the_starter_who_did_least_and_counts_what_he_adds() -> None:
    gobert = make_player("Gobert", key="g", position="C", selected_position="C", stats={"12": "5"}, points="5")
    guard = make_player("Guard", key="p", position="PG", selected_position="PG", stats={"12": "20"}, points="20")
    jackson = make_player("Jackson", key="j", position="PF,C", selected_position="IL", stats=SAT)
    usual = YahooLine(stats={"12": "16"}, points="16")

    found = absences.healthy(4, ON, [gobert, guard, jackson], {"j": usual}, ("PG", "C"), points, minutes={})

    assert (found.period.scored, found.period.best) == (25, 36)
    assert [(row.player, row.lost) for row in found.period.benched] == [("Jackson", 11)]
    assert (found.added, found.dropped) == ((usual,), (gobert,))


def test_a_starter_out_hurt_scored_nothing_and_his_slot_is_his_again() -> None:
    jackson = make_player("Jackson", key="j", position="C", selected_position="C", stats=SAT)
    usual = YahooLine(stats={"12": "16"}, points="16")

    found = absences.healthy(4, ON, [jackson], {"j": usual}, ("C",), points, minutes={})

    assert (found.period.scored, found.period.best) == (0, 16)
    assert (found.added, found.dropped) == ((usual,), ())


def test_a_player_out_hurt_who_fits_no_slot_left_adds_nothing() -> None:
    guard = make_player("Guard", key="p", position="PG", selected_position="PG", stats={"12": "20"}, points="20")
    jackson = make_player("Jackson", key="j", position="C", selected_position="IL", stats=SAT)

    found = absences.healthy(4, ON, [guard, jackson], {"j": YahooLine(points="16")}, ("PG",), points, minutes={})

    assert found.period.benched == () and (found.added, found.dropped) == ((), ())
