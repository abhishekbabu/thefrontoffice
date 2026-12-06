"""Tests for the free agents the manager is watching: `application/watchlist.py`."""

from support.stores import FakePlayerListStore
from support.wiring import FakeCompetition

from thefrontoffice.application.watchlist import MAX_WATCHED, WatchedPlayers
from thefrontoffice.domain.errors import PlayerNotFoundError
from thefrontoffice.domain.models import PlayerDetail, RoleDependence, RoleDirection, RoleTeammate, WatchMark


def _role(direction: RoleDirection = "boosted", *, back: bool = False) -> RoleDependence:
    return RoleDependence(
        direction=direction,
        teammates=[RoleTeammate(name="Cade Cunningham", status="O")],
        back=back,
        measure="pts",
        label="Without Cade Cunningham (PG, O)",
        figures="31.0/game in 3 games · 18.0 with",
    )


class _Drawers(FakeCompetition):
    """Each player's drawer by id; any other id is not in the league."""

    def __init__(self, **players: PlayerDetail) -> None:
        self.players = players
        self.read: list[str] = []

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        self.read.append(player_id)
        if player_id not in self.players:
            raise PlayerNotFoundError([player_id])
        return self.players[player_id]


def _detail(pid: str, *roles: RoleDependence, available: bool = True) -> PlayerDetail:
    return PlayerDetail(
        player_id=pid, name=pid.title(), position="PG", team="DET", available=available, dependences=list(roles)
    )


def _watching(provider: _Drawers, *ids: str) -> WatchedPlayers:
    watched = WatchedPlayers(FakePlayerListStore(), "nba-yahoo", provider)
    for pid in ids:
        watched.mark("L1", WatchMark(player_id=pid, watched=True))
    return watched


def test_a_star_is_kept_per_league_in_the_order_starred_and_cleared_alone() -> None:
    watched = WatchedPlayers(FakePlayerListStore(), "nba-yahoo")
    watched.mark("L1", WatchMark(player_id="a", watched=True))
    watched.mark("L1", WatchMark(player_id="b", watched=True))

    assert watched.mark("L1", WatchMark(player_id="a", watched=False)).player_ids == ["b"]
    assert watched.listed("L2").player_ids == []


def test_past_the_cap_the_oldest_star_goes() -> None:
    watched = WatchedPlayers(FakePlayerListStore(), "nba-yahoo")
    for i in range(MAX_WATCHED + 1):
        watched.mark("L1", WatchMark(player_id=str(i), watched=True))

    assert watched.listed("L1").player_ids == [str(i) for i in range(1, MAX_WATCHED + 1)]


def test_a_watched_free_agent_whose_teammate_is_out_becomes_a_streamer_add() -> None:
    watched = _watching(_Drawers(duren=_detail("duren", _role("leans"), _role())), "duren")

    [item] = watched.items("L1")

    assert (item.kind, item.player_id, item.pickup) == ("waiver", "duren", "streamer")
    assert "Cade Cunningham" in item.reason


def test_no_add_where_his_role_is_not_open_or_somebody_holds_him() -> None:
    provider = _Drawers(
        back=_detail("back", _role(back=True)),
        leans=_detail("leans", _role("leans")),
        held=_detail("held", _role(), available=False),
    )

    assert _watching(provider, "back", "leans", "held").items("L1") == []


def test_a_player_the_list_already_moves_or_whose_drawer_fails_is_left_out() -> None:
    provider = _Drawers(moved=_detail("moved", _role()))

    assert _watching(provider, "moved", "gone").items("L1", skip=["moved"]) == []
    assert provider.read == ["gone"]


def test_without_a_provider_nothing_is_read() -> None:
    watched = WatchedPlayers(FakePlayerListStore(), "nba-yahoo")
    watched.mark("L1", WatchMark(player_id="a", watched=True))

    assert watched.items("L1") == []


def test_an_add_is_filed_as_the_competitions_own_move() -> None:
    provider = _Drawers(saka=_detail("saka", _role()))
    watched = WatchedPlayers(FakePlayerListStore(), "premier-league-fpl", provider, move="transfer")
    watched.mark("L1", WatchMark(player_id="saka", watched=True))

    [item] = watched.items("L1")

    assert item.kind == "transfer"
