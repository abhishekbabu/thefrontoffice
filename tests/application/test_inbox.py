"""Tests for the inbox across leagues: `application/inbox.py`."""

from collections.abc import Sequence
from datetime import UTC, datetime

from thefrontoffice.application.inbox import InboxEngine, InboxSource
from thefrontoffice.domain.errors import FrontOfficeError, PlatformUnavailableError
from thefrontoffice.domain.models import Action, Deadline, ItemMark, Urgency
from thefrontoffice.domain.ports import LeagueRef

SUNDAY = Deadline(at=datetime(2026, 12, 6, 18, tzinfo=UTC), locks="kickoff")
SATURDAY = Deadline(at=datetime(2026, 12, 5, 12, tzinfo=UTC), locks="GW14 deadline")


def _action(key: str, *, deadline: Deadline | None = None, urgency: Urgency = "soon") -> Action:
    return Action(kind="lineup", urgency=urgency, title=key, reason="", key=key, deadline=deadline)


def _source(
    key: str,
    to_do: dict[str, Sequence[Action] | FrontOfficeError],
    *,
    unlisted: FrontOfficeError | None = None,
) -> InboxSource:
    """A competition whose leagues are `to_do`'s keys, each answering its list or failing with its error."""

    def leagues() -> list[LeagueRef]:
        if unlisted is not None:
            raise unlisted
        return [LeagueRef(league_id=league_id, name=f"League {league_id}") for league_id in to_do]

    def read(league_id: str) -> Sequence[Action]:
        found = to_do[league_id]
        if isinstance(found, FrontOfficeError):
            raise found
        return found

    return InboxSource(key=key, leagues=leagues, to_do=read)


def test_every_leagues_items_are_merged_soonest_lock_first() -> None:
    engine = InboxEngine(
        [
            _source("nfl-sleeper", {"1": [_action("sun", deadline=SUNDAY), _action("undated")]}),
            _source("premier-league-fpl", {"2": [_action("sat", deadline=SATURDAY)]}),
        ]
    )

    items = engine.inbox().items

    assert [(i.key, i.league_id, i.league, i.action.key) for i in items] == [
        ("premier-league-fpl", "2", "League 2", "sat"),
        ("nfl-sleeper", "1", "League 1", "sun"),
        ("nfl-sleeper", "1", "League 1", "undated"),
    ]


def test_only_this_weeks_items_left_showing_come_through() -> None:
    hidden = _action("hidden").model_copy(update={"mark": ItemMark(hidden="dismissed")})
    engine = InboxEngine([_source("nfl-sleeper", {"1": [hidden, _action("later", urgency="later"), _action("now")]})])

    assert [i.action.key for i in engine.inbox().items] == ["now"]


def test_a_league_that_fails_is_its_own_failure_beside_the_rest() -> None:
    down = PlatformUnavailableError("Sleeper")
    engine = InboxEngine([_source("nfl-sleeper", {"1": down, "2": [_action("ok")]})])

    view = engine.inbox()

    assert [i.action.key for i in view.items] == ["ok"]
    [failure] = view.failures
    assert (failure.key, failure.league_id, failure.league, failure.error) == ("nfl-sleeper", "1", "League 1", down)


def test_a_competition_whose_leagues_will_not_list_is_one_failure() -> None:
    down = PlatformUnavailableError("Yahoo")
    engine = InboxEngine([_source("nba-yahoo", {}, unlisted=down), _source("nfl-sleeper", {"1": [_action("ok")]})])

    view = engine.inbox()

    assert [i.action.key for i in view.items] == ["ok"]
    assert [(f.key, f.league_id, f.error) for f in view.failures] == [("nba-yahoo", "", down)]


def test_no_competition_ready_is_an_empty_inbox() -> None:
    view = InboxEngine([]).inbox()

    assert (view.items, view.failures) == ([], [])
