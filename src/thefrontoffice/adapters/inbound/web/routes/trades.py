"""The trades worth offering, and an offer received priced as one."""

from typing import Annotated

from fastapi import APIRouter, Query

from thefrontoffice.adapters.inbound.web.routes.deps import LEAGUE, Capability, CurrentWiring, Entry
from thefrontoffice.domain.models import Counters, Offer, OfferVerdict, Shopping, TradeLog, Trades, TradeWindow
from thefrontoffice.domain.ports import (
    CounterProvider,
    OfferProvider,
    ShopProvider,
    TradeLogProvider,
    TradeMarketProvider,
)

router = APIRouter(prefix=LEAGUE)


@router.get("/trades", response_model=Trades)
def trades(
    key: str,
    league_id: str,
    wiring: CurrentWiring,
    entry: Entry,
    provider: Annotated[TradeMarketProvider, Capability(TradeMarketProvider)],
) -> Trades:
    """The trades that would most raise your playoff chance and that the other side gains from too.

    Its own route because it plays the season out once per trade tried —
    seconds, not the instant a table should take to appear.
    """
    return wiring.market(entry, provider).trades(league_id)


@router.get("/trades/window", response_model=TradeWindow)
def trade_window(
    key: str, league_id: str, provider: Annotated[TradeMarketProvider, Capability(TradeMarketProvider)]
) -> TradeWindow:
    """Whether the league takes trades now, and why not: read without pricing anything, so a page asks it before it
    offers to shop a player or weigh an offer."""
    return provider.trade_window(league_id)


@router.get("/trades/offer", response_model=OfferVerdict)
def offer(
    key: str,
    league_id: str,
    offered: Annotated[Offer, Query()],
    wiring: CurrentWiring,
    entry: Entry,
    provider: Annotated[OfferProvider, Capability(OfferProvider)],
) -> OfferVerdict:
    """Any offer, priced as a trade worth offering is, with the call on it: a what-if, kept nowhere.

    A read: nothing is sent to the league and nothing kept, so the trade log never reads a look as an offer.
    """
    return wiring.offers(entry, provider).evaluate(league_id, offered)


@router.post("/trades/offer", response_model=OfferVerdict)
def record_offer(key: str, league_id: str, offered: Offer, wiring: CurrentWiring) -> OfferVerdict:
    """An offer you received, priced as the GET prices it, its call kept for the trade log to read the trade it
    becomes against; asked again, the call on the same players is replaced.

    Nothing is sent to the league.
    """
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    entry = wiring.registry.by_key(key)
    return wiring.offers(entry, entry.open_as(OfferProvider)).record(league_id, offered)


@router.get("/trades/offer/counters", response_model=Counters)
def counters(
    key: str,
    league_id: str,
    offered: Annotated[Offer, Query()],
    wiring: CurrentWiring,
    entry: Entry,
    provider: Annotated[CounterProvider, Capability(CounterProvider)],
) -> Counters:
    """The counters to an offer received worth sending back, best first, each pitched on the partner's needs.

    Its own request beside the offer's: it plays the season out once per counter tried, seconds the verdict
    should not wait on.
    """
    return wiring.counters(entry, provider).counters(league_id, offered)


@router.get("/trades/shop", response_model=Shopping)
def shop(
    key: str,
    league_id: str,
    player_id: str,
    wiring: CurrentWiring,
    entry: Entry,
    provider: Annotated[ShopProvider, Capability(ShopProvider)],
    team_id: str | None = None,
) -> Shopping:
    """Where one of your players could go: the trades giving him, with every team or `team_id`, each called as an
    offer would be.

    Its own request: it plays the season out once per target, seconds the page should not wait on.
    """
    return wiring.shop(entry, provider).shop(league_id, player_id, team_id)


@router.get("/trades/log", response_model=TradeLog)
def trade_log(
    key: str,
    league_id: str,
    wiring: CurrentWiring,
    entry: Entry,
    provider: Annotated[TradeLogProvider, Capability(TradeLogProvider)],
) -> TradeLog:
    """The trades you made this season, each with its call as an offer and both sides' scoring since."""
    return wiring.trade_log(entry, provider).log(league_id)
