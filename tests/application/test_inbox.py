"""Tests for the inbox across leagues: `application/inbox.py`."""

from collections.abc import Sequence
from datetime import UTC, datetime

from support.stores import FakeLeaguePinStore

from thefrontoffice.application.inbox import InboxEngine, InboxSource
from thefrontoffice.application.pins import LeaguePins
from thefrontoffice.domain.errors import FrontOfficeError, PlatformUnavailableError
from thefrontoffice.domain.models import Action, Deadline, ItemMark, LeaguePin, MoveBudget, Urgency, WeekGlance
from thefrontoffice.domain.ports import LeagueRef

SUNDAY = Deadline(at=datetime(2026, 12, 6, 18, tzinfo=UTC), locks="kickoff")
SATURDAY = Deadline(at=datetime(2026, 12, 5, 12, tzinfo=UTC), locks="GW14 deadline")


def _action(key: str, *, deadline: Deadline | None = None, urgency: Urgency = "soon") -> Action:
    return Action(kind="lineup", urgency=urgency, title=key, reason="", key=key, deadline=deadline)


def _source(
    key: str,
    to_do: dict[str, Sequence[Action] | WeekGlance | FrontOfficeError],
    *,
    unlisted: FrontOfficeError | None = None,
    public: Sequence[str] = (),
    untouchable: frozenset[str] | FrontOfficeError = frozenset(),
) -> InboxSource:
    """A competition whose leagues are `to_do`'s keys, each answering its list (or its whole week) or failing with its error."""

    def leagues() -> list[LeagueRef]:
        if unlisted is not None:
            raise unlisted
        return [
            LeagueRef(league_id=league_id, name=f"League {league_id}", public=league_id in public)
            for league_id in to_do
        ]

    def read(league_id: str) -> WeekGlance:
        found = to_do[league_id]
        if isinstance(found, FrontOfficeError):
            raise found
        return found if isinstance(found, WeekGlance) else WeekGlance(actions=list(found))

    def marks(league_id: str) -> frozenset[str]:
        if isinstance(untouchable, FrontOfficeError):
            raise untouchable
        return untouchable

    return InboxSource(key=key, leagues=leagues, to_do=read, untouchable=marks)


def _engine(*sources: InboxSource, pins: LeaguePins | None = None) -> InboxEngine:
    return InboxEngine(sources, pins=pins or LeaguePins(FakeLeaguePinStore()))


def test_every_leagues_items_are_merged_soonest_lock_first() -> None:
    engine = _engine(
        _source("nfl-sleeper", {"1": [_action("sun", deadline=SUNDAY), _action("undated")]}),
        _source("premier-league-fpl", {"2": [_action("sat", deadline=SATURDAY)]}),
    )

    items = engine.inbox().items

    assert [(i.key, i.league_id, i.league, i.action.key) for i in items] == [
        ("premier-league-fpl", "2", "League 2", "sat"),
        ("nfl-sleeper", "1", "League 1", "sun"),
        ("nfl-sleeper", "1", "League 1", "undated"),
    ]


def test_only_this_weeks_items_left_showing_come_through() -> None:
    hidden = _action("hidden").model_copy(update={"mark": ItemMark(hidden="dismissed")})
    engine = _engine(_source("nfl-sleeper", {"1": [hidden, _action("later", urgency="later"), _action("now")]}))

    assert [i.action.key for i in engine.inbox().items] == ["now"]


def test_each_league_read_says_where_you_stand_in_it() -> None:
    engine = _engine(
        _source("nba-yahoo", {"1": WeekGlance(record="7-5", win=0.12)}), _source("premier-league-fpl", {"2": []})
    )

    leagues = engine.inbox().leagues

    assert [(s.key, s.league_id, s.league, s.record, s.win) for s in leagues] == [
        ("nba-yahoo", "1", "League 1", "7-5", 0.12),
        ("premier-league-fpl", "2", "League 2", "", None),
    ]


def test_a_league_that_fails_is_its_own_failure_beside_the_rest() -> None:
    down = PlatformUnavailableError("Sleeper")
    engine = _engine(_source("nfl-sleeper", {"1": down, "2": [_action("ok")]}))

    view = engine.inbox()

    assert [i.action.key for i in view.items] == ["ok"]
    assert [s.league_id for s in view.leagues] == ["2"]
    [failure] = view.failures
    assert (failure.key, failure.league_id, failure.league, failure.error) == ("nfl-sleeper", "1", "League 1", down)


def test_a_competition_whose_leagues_will_not_list_is_one_failure() -> None:
    down = PlatformUnavailableError("Yahoo")
    engine = _engine(_source("nba-yahoo", {}, unlisted=down), _source("nfl-sleeper", {"1": [_action("ok")]}))

    view = engine.inbox()

    assert [i.action.key for i in view.items] == ["ok"]
    assert [(f.key, f.league_id, f.error) for f in view.failures] == [("nba-yahoo", "", down)]


def test_no_competition_ready_is_an_empty_inbox() -> None:
    view = _engine().inbox()

    assert (view.items, view.leagues, view.failures) == ([], [], [])


def test_each_league_says_its_week_and_what_is_left_of_its_moves() -> None:
    adds = MoveBudget(kind="adds", amount=1, limit=4)
    glance = WeekGlance(window="Week 7", opponent="Lizzo", budget=[adds], race="You clinch with a win")
    engine = _engine(_source("nba-yahoo", {"1": glance}))

    [status] = engine.inbox().leagues

    assert (status.window, status.opponent, status.budget, status.race) == (
        "Week 7",
        "Lizzo",
        [adds],
        "You clinch with a win",
    )


def test_pinned_leagues_lead_then_private_then_public() -> None:
    pins = LeaguePins(FakeLeaguePinStore())
    pins.pin(LeaguePin(key="nba-yahoo", league_id="4", pinned=True))
    engine = _engine(
        _source("nba-yahoo", {"1": [], "2": [], "3": [], "4": []}, public=("1", "4")),
        _source("nfl-sleeper", {"5": []}),
        pins=pins,
    )

    leagues = engine.inbox().leagues

    assert [(s.league_id, s.pinned, s.public) for s in leagues] == [
        ("4", True, True),
        ("2", False, False),
        ("3", False, False),
        ("5", False, False),
        ("1", False, True),
    ]


def _add(key: str, *, drop: str) -> Action:
    return Action(
        kind="waiver", urgency="soon", title=key, reason="", key=key, player_id=key, drop=drop, pickup="keeper"
    )


def test_each_league_carries_its_best_add_that_drops_nobody_untouchable() -> None:
    engine = _engine(
        _source(
            "nba-yahoo",
            {"1": [_add("cuts-star", drop="star"), _add("cuts-bench", drop="bench")]},
            untouchable=frozenset({"star"}),
        ),
        _source("premier-league-fpl", {"2": [_action("lineup")]}),
    )

    streams = {s.league_id: s.stream.key if s.stream else None for s in engine.inbox().leagues}

    assert streams == {"1": "cuts-bench", "2": None}


def test_a_league_whose_untouchables_will_not_read_has_no_stream_but_is_still_listed() -> None:
    engine = _engine(_source("nba-yahoo", {"1": [_add("cuts", drop="x")]}, untouchable=PlatformUnavailableError("FPL")))

    [status] = engine.inbox().leagues

    assert (status.league_id, status.stream) == ("1", None)
