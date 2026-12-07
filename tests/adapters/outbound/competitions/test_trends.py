from collections.abc import Sequence

from thefrontoffice.adapters.outbound.competitions.trends import board, boosted, mean
from thefrontoffice.domain.models import Holder, RoleDependence, UsageTrend
from thefrontoffice.domain.models.trends import opportunity, trend


def _row(name: str, held: Holder, minutes: float, usage: float = 10.0) -> UsageTrend:
    measures = [opportunity("Min", minutes, 20.0, step=4.0), opportunity("Usg", usage, 10.0, step=2.0)]
    return trend(player_id=name, name=name, held=held, games=5, measures=measures)


def _role(direction: str) -> RoleDependence:
    return RoleDependence.model_validate(
        {"direction": direction, "teammates": [], "back": False, "measure": "pts", "label": "x", "figures": "y"}
    )


def test_a_board_keeps_all_of_yours_and_only_the_rising_roles_of_everyone_else() -> None:
    rows = [_row("mine-flat", "mine", 20.0), _row("free-up", "free", 30.0), _row("free-flat", "free", 20.0)]

    shown = board(rows, recent="last 5 games", season="season")

    assert {t.name for t in shown.trends} == {"mine-flat", "free-up"}
    assert (shown.recent, shown.season) == ("last 5 games", "season")


def test_a_board_caps_each_others_holder_and_puts_breakouts_first() -> None:
    rows = [_row(f"free-{m}", "free", m) for m in (25.0, 30.0, 35.0)] + [
        _row("rival-breakout", "rival", 25.0, usage=14.0)
    ]

    shown = board(rows, recent="r", season="s", limit=2)

    assert [t.name for t in shown.trends] == ["rival-breakout", "free-35.0", "free-30.0"]


def test_the_cap_keeps_a_breakout_over_a_bigger_plain_rise() -> None:
    rows = [_row(f"free-{m}", "free", m) for m in (35.0, 40.0)] + [_row("free-bo", "free", 25.0, usage=14.0)]

    shown = board(rows, recent="r", season="s", limit=2)

    assert [t.name for t in shown.trends] == ["free-bo", "free-40.0"]
    assert shown.wire_breakouts == sum(t.breakout for t in shown.trends)


def test_every_rising_role_on_the_wire_is_counted_past_the_cap() -> None:
    rows = [_row(f"free-{m}", "free", m) for m in (25.0, 30.0, 35.0)] + [_row("free-bo", "free", 30.0, usage=14.0)]

    shown = board(rows, recent="r", season="s", limit=2)

    assert sum(t.held == "free" for t in shown.trends) == 2
    assert (shown.wire_rising, shown.wire_breakouts) == (4, 1)


def test_reasons_are_read_once_for_the_rising_rows_shown_alone() -> None:
    asked: list[list[str]] = []
    role = _role("boosted")

    def reasons(rows: Sequence[UsageTrend]) -> dict[str, RoleDependence]:
        asked.append([t.name for t in rows])
        return {"up": role}

    rows = [_row("up", "free", 30.0), _row("flat", "free", 20.0), _row("mine", "mine", 20.0)]
    shown = board(rows, recent="r", season="s", reasons=reasons)

    assert asked == [["up"]]
    assert [t.reason for t in shown.trends] == [role, None]


def test_the_teammate_a_role_grew_without_is_the_first_one_out_now() -> None:
    behind, out = _role("behind"), _role("boosted")

    assert boosted([behind, out]) is out
    assert boosted([behind]) is None


def test_a_mean_of_nothing_is_nought() -> None:
    assert (mean([1.0, 2.0]), mean([])) == (1.5, 0.0)
