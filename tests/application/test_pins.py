"""Tests for the pinned leagues: `application/pins.py`."""

from support.stores import FakeLeaguePinStore

from thefrontoffice.application.pins import LeaguePins
from thefrontoffice.domain.models import LeaguePin


def test_pins_are_kept_in_the_order_pinned_across_competitions() -> None:
    pins = LeaguePins(FakeLeaguePinStore())

    pins.pin(LeaguePin(key="nba-yahoo", league_id="1", pinned=True))
    after = pins.pin(LeaguePin(key="nfl-sleeper", league_id="1", pinned=True))

    assert [(league.key, league.league_id) for league in after.leagues] == [("nba-yahoo", "1"), ("nfl-sleeper", "1")]
    assert pins.of() == {("nba-yahoo", "1"), ("nfl-sleeper", "1")}


def test_taking_a_pin_off_leaves_the_others() -> None:
    pins = LeaguePins(FakeLeaguePinStore())
    pins.pin(LeaguePin(key="nba-yahoo", league_id="1", pinned=True))
    pins.pin(LeaguePin(key="nba-yahoo", league_id="2", pinned=True))

    after = pins.pin(LeaguePin(key="nba-yahoo", league_id="1", pinned=False))

    assert [league.league_id for league in after.leagues] == ["2"]


def test_pinning_twice_keeps_one_pin() -> None:
    pins = LeaguePins(FakeLeaguePinStore())
    pins.pin(LeaguePin(key="nba-yahoo", league_id="1", pinned=True))

    assert len(pins.pin(LeaguePin(key="nba-yahoo", league_id="1", pinned=True)).leagues) == 1
