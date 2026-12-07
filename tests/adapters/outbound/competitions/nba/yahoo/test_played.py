"""Tests for a finished basketball week as it stood before it began: `nba/yahoo/played.py`."""

from datetime import date

from support.nba import FakeYahoo

from thefrontoffice.adapters.outbound.competitions.nba.yahoo.played import ended, unplayed, yours_first
from thefrontoffice.adapters.outbound.platforms.yahoo.types import MatchupSide, Pairing

SCORED = FakeYahoo().settings().categories
PTS, TO = (next(c.stat_id for c in SCORED if c.name == name) for name in ("PTS", "TO"))


def _pairing(first: MatchupSide, second: MatchupSide) -> Pairing:
    return Pairing(start=date(2026, 2, 9), end=date(2026, 2, 15), mine=first, opponent=second, status="postevent")


def _side(key: str, points: str = "", **stats: str) -> MatchupSide:
    return MatchupSide(team_key=key, name=key.upper(), points=points, stats=dict(stats))


def test_your_side_is_read_first_and_a_rivals_tie_as_listed() -> None:
    found = _pairing(_side("t.2"), _side("t.1"))

    assert yours_first(found, "t.1").mine.team_key == "t.1"
    assert yours_first(found, "t.9").mine.team_key == "t.2"


def test_a_week_before_it_began_has_nothing_on_the_board() -> None:
    found = unplayed(_pairing(_side("t.1", "6", **{PTS: "400"}), _side("t.2", "3")))

    assert (found.mine.points, found.mine.stats, found.opponent.points) == ("0", {}, "0")
    assert (found.mine.team_key, found.opponent.team_key) == ("t.1", "t.2")


def test_a_category_week_ends_on_the_categories_each_side_leads_fewest_turnovers_winning() -> None:
    found = _pairing(_side("t.1", **{PTS: "400", TO: "20"}), _side("t.2", **{PTS: "380", TO: "15"}))

    mine, theirs, categories = ended(found, SCORED, by_points=False)

    assert (mine, theirs) == (1.0, 1.0)
    assert categories == {"PTS": 1.0, "TO": 0.0}


def test_a_points_week_ends_on_each_sides_points() -> None:
    assert ended(_pairing(_side("t.1", "612.5"), _side("t.2", "-")), SCORED, by_points=True) == (612.5, 0.0, {})
