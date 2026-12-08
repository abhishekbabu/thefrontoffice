"""Players: your roster, one player's drawer, a comparison, a search by name, who is untouchable, and moves planned."""

from typing import Annotated

from fastapi import APIRouter, Query

from thefrontoffice.adapters.inbound.web.routes.deps import LEAGUE, Capability, CurrentWiring, Entry, Provider
from thefrontoffice.application import comparing
from thefrontoffice.application.market_calls import card_reads
from thefrontoffice.domain.errors import InvalidRequestError
from thefrontoffice.domain.models import (
    MAX_COMPARED,
    PlannedMoveDraft,
    PlayerCard,
    PlayerComparison,
    PlayerDetail,
    PlayerOrder,
    PlayerRef,
    RosterPlan,
    UntouchableMark,
    Untouchables,
    UsageTrends,
    Watchlist,
    WatchMark,
)
from thefrontoffice.domain.ports import PlayerSearchProvider, PlayerTabProvider, UsageTrendProvider

router = APIRouter(prefix=LEAGUE)


@router.get("/roster", response_model=list[PlayerCard])
def roster(
    key: str,
    league_id: str,
    order: Annotated[PlayerOrder, Query()],
    wiring: CurrentWiring,
    entry: Entry,
    provider: Provider,
) -> list[PlayerCard]:
    """One card per player, with per-competition columns rendered generically, in the order asked.

    The columns are the competition's own vocabulary — FPL sends Price and xGI,
    football sends Depth — so the client reads whatever keys arrive rather
    than being taught each competition. Ordered here, by the rule a page of
    the wire is, so a column sorts alike on every table. Each call on a
    player's price is kept for the accuracy page as it first appears.
    """
    cards = provider.roster(league_id)
    if wiring.markets is not None:
        wiring.markets.observe(entry.key, league_id, card_reads(cards))
    return order.ordered(wiring.calls(provider, league_id).cards(cards))


@router.get("/players/trends", response_model=UsageTrends)
def usage_trends(
    key: str, league_id: str, provider: Annotated[UsageTrendProvider, Capability(UsageTrendProvider)]
) -> UsageTrends:
    """Whose share of the game is moving: yours, and the biggest rising roles on the wire and the league's rosters."""
    return provider.usage_trends(league_id)


@router.get("/players/{player_id}", response_model=PlayerDetail)
def player(
    key: str, league_id: str, player_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider
) -> PlayerDetail:
    """Everything worth knowing about one player, when someone asks; the call on his price kept as on a roster."""
    detail = provider.player(league_id, player_id)
    if wiring.markets is not None:
        wiring.markets.observe(entry.key, league_id, [(detail.player_id, detail.name, detail.market)])
    return wiring.calls(provider, league_id).detail(detail)


@router.get("/players/{player_id}/tabs/{tab}", response_model=PlayerDetail)
def player_tab(
    key: str,
    league_id: str,
    player_id: str,
    tab: str,
    wiring: CurrentWiring,
    provider: Annotated[PlayerTabProvider, Capability(PlayerTabProvider)],
) -> PlayerDetail:
    """One tab of a player's drawer that is read only when opened (`PlayerDetail.deferred`), its call said as the
    drawer says it."""
    return wiring.calls(provider, league_id).detail(provider.player_tab(league_id, player_id, tab))


@router.get("/compare", response_model=PlayerComparison)
def compare(key: str, league_id: str, ids: Annotated[list[str], Query()], wiring: CurrentWiring) -> PlayerComparison:
    """Up to four players side by side, from what each one's drawer shows."""
    # Counted before the competition is opened, so a request asking too much is refused as such.
    if not 1 <= len(ids) <= MAX_COMPARED:
        raise InvalidRequestError([f"Compare 1 to {MAX_COMPARED} players."])
    provider = wiring.registry.by_key(key).open()
    compared = comparing.comparison([provider.player(league_id, player_id) for player_id in ids])
    return wiring.calls(provider, league_id).comparison(compared)


@router.get("/players", response_model=list[PlayerRef])
def search_players(
    key: str,
    league_id: str,
    provider: Annotated[PlayerSearchProvider, Capability(PlayerSearchProvider)],
    search: str = "",
) -> list[PlayerRef]:
    """Players whose name holds `search`, rostered or not, for a comparison to add."""
    return provider.search_players(league_id, search)


@router.get("/untouchables", response_model=Untouchables)
def untouchables(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> Untouchables:
    """The players on your roster you marked untouchable: never a drop, a trade away or a sale.

    A read: a mark on a player no longer yours is hidden, against the roster as it reads now, never deleted.
    """
    return wiring.untouchable(entry).listed(league_id, lambda: (p.player_id for p in provider.roster(league_id)))


@router.post("/untouchables", response_model=Untouchables)
def mark_untouchable(key: str, league_id: str, mark: UntouchableMark, wiring: CurrentWiring) -> Untouchables:
    """Mark one player untouchable, or clear his mark; every untouchable in the league after it."""
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    return wiring.untouchable(wiring.registry.by_key(key)).mark(league_id, mark)


@router.get("/plans", response_model=RosterPlan)
def plans(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> RosterPlan:
    """Every move planned in the league for a later day, soonest first."""
    return wiring.plan(entry, provider).listed(league_id)


@router.post("/plans", response_model=RosterPlan)
def plan_move(key: str, league_id: str, draft: PlannedMoveDraft, wiring: CurrentWiring) -> RosterPlan:
    """Plan a move for its day; every move planned after it. A drop of an untouchable is refused."""
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    entry = wiring.registry.by_key(key)
    return wiring.plan(entry, entry.open()).plan(league_id, draft)


@router.put("/plans/{move_id}", response_model=RosterPlan)
def replan_move(key: str, league_id: str, move_id: str, draft: PlannedMoveDraft, wiring: CurrentWiring) -> RosterPlan:
    """Change one planned move, keeping its id; every move planned after it. A drop of an untouchable is refused."""
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    entry = wiring.registry.by_key(key)
    return wiring.plan(entry, entry.open()).edit(league_id, move_id, draft)


@router.delete("/plans/{move_id}", response_model=RosterPlan)
def unplan_move(
    key: str, league_id: str, move_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider
) -> RosterPlan:
    """Forget one planned move; every move planned after it."""
    return wiring.plan(entry, provider).remove(league_id, move_id)


@router.get("/watchlist", response_model=Watchlist)
def watchlist(key: str, league_id: str, wiring: CurrentWiring, entry: Entry) -> Watchlist:
    """The free agents you starred: the to-do list names an add for one once his role opens."""
    return wiring.watchlist(entry).listed(league_id)


@router.post("/watchlist", response_model=Watchlist)
def mark_watched(key: str, league_id: str, mark: WatchMark, wiring: CurrentWiring) -> Watchlist:
    """Star one player, or clear his star; the watchlist after it."""
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    return wiring.watchlist(wiring.registry.by_key(key)).mark(league_id, mark)
