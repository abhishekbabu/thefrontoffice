"""Tests for the adds a basketball team makes for the fantasy playoffs: `nba/playoff_streams.py`."""

from dataclasses import replace

from support.nba import make_player

from thefrontoffice.adapters.outbound.competitions.nba.playoff_streams import ADDS, Season, to_do
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooPlayer
from thefrontoffice.domain.models import PlayoffPeriod, PlayoffRun

NEAR = Season(start=21, week=20)
"""The week before the playoffs."""


def _player(name: str, slot: str = "") -> YahooPlayer:
    return make_player(name, key=name, selected_position=slot)


def _read(player: YahooPlayer, per_game: float) -> Reading:
    return Reading(player=player, line={}, per_game=per_game, games=3)


def _run(games: int, strength: float) -> PlayoffRun:
    return PlayoffRun(
        periods=[PlayoffPeriod(label="W21", games=games)], games=games, strength=strength, summary=f"{games} games"
    )


STAR, SOLID = _player("Star", "PG"), _player("Solid", "SG")
WEAK, SPARE = _player("Weak", "BN"), _player("Spare", "BN")
ROSTER = [STAR, SOLID, WEAK, SPARE]
"""Star and Solid are the kept half; Weak goes first, then Spare."""

DUREN, LOPEZ, IDLE = _player("Duren"), _player("Lopez"), _player("Idle")


def _readings(**extra: Reading) -> dict[str, Reading]:
    found = {
        p.player_key: _read(p, per)
        for p, per in ((STAR, 40.0), (SOLID, 30.0), (WEAK, 10.0), (SPARE, 12.0), (DUREN, 14.0), (LOPEZ, 13.0))
    }
    found[IDLE.player_key] = _read(IDLE, 20.0)
    return found | extra


RUNS = {
    "Star": _run(4, 1.0),
    "Solid": _run(4, 1.0),
    "Weak": _run(2, 0.6),
    "Spare": _run(3, 0.8),
    "Duren": _run(4, 1.2),
    "Lopez": _run(4, 1.15),
    "Idle": _run(2, 0.5),
}


def _to_do(readings: dict[str, Reading], room: int = 3, keep: set[str] | None = None, season: Season = NEAR):
    wire = [readings[p.player_key] for p in (DUREN, LOPEZ, IDLE)]
    return to_do(ROSTER, wire, readings, RUNS, room, keep or set(), True, season)


def test_a_free_agent_with_more_and_softer_playoff_games_streams_over_the_weakest_drop() -> None:
    """Duren and Lopez both outplay Weak and Spare; Idle, better a game, has the shorter run and is never offered."""
    items = _to_do(_readings())

    assert [(a.player_id, a.drop, a.pickup, a.kind) for a in items] == [
        ("Duren", "Weak", "streamer", "waiver"),
        ("Lopez", "Spare", "streamer", "waiver"),
    ]
    assert len(items) == ADDS
    assert items[0].urgency == "later"
    assert items[0].key == "playoff-stream:Duren:Weak"


def test_the_adds_the_weeks_moves_leave_cap_them() -> None:
    assert [a.player_id for a in _to_do(_readings(), room=1)] == ["Duren"]
    assert _to_do(_readings(), room=0) == []


def test_an_untouchable_or_a_player_the_list_already_moves_is_never_dropped_nor_picked_up() -> None:
    items = _to_do(_readings(), keep={"Weak", "Duren"})

    assert [(a.player_id, a.drop) for a in items] == [("Lopez", "Spare")]


def test_his_news_and_role_count_as_well_as_his_schedule() -> None:
    """Duren's schedule is the best, but trade talk in his news keeps him off the list; Lopez is ruled out."""
    readings = _readings(
        Duren=replace(_read(DUREN, 14.0), talk="Pistons shopping Duren"),
        Lopez=_read(replace(LOPEZ, status="O"), 13.0),
    )

    assert _to_do(readings) == []


def test_nothing_is_offered_before_the_week_ahead_of_the_playoffs_and_it_is_soon_during_them() -> None:
    assert _to_do(_readings(), season=Season(start=21, week=19)) == []
    assert _to_do(_readings(), season=Season(start=0, week=20)) == []
    assert {a.urgency for a in _to_do(_readings(), season=Season(start=21, week=22))} == {"soon"}


def test_an_open_roster_spot_is_taken_before_anyone_is_dropped() -> None:
    wire = [_readings()[p.player_key] for p in (DUREN,)]

    [item] = to_do(ROSTER, wire, _readings(), RUNS, 2, set(), True, NEAR, open_spots=1)

    assert (item.player_id, item.drop) == ("Duren", "")
