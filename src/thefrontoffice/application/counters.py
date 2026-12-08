"""The counters to an offer received worth sending back, each with the pitch its partner's needs make for it.

The provider searches the offer's two rosters for its counters (`CounterProvider`):
an add-on asked, a two-for-two, a player of yours in place of an untouchable.
This plays each out against the season as `MarketEngine` plays a trade it
found — one seed, the same draws — keeps those worth offering that the other
side would also take — no long shot on names or weeks (`judge`) — and ranks them, the likelier first, on the figure that matters where you
stand. Each is pitched from the other side's needs, in figures the engine
read, never words a model chose: which of its weak margins the counter lifts,
and the spot it frees for a player due back.
"""

import logging
from collections.abc import Callable

from thefrontoffice.application.builds import Builds, applied
from thefrontoffice.application.offers import check
from thefrontoffice.application.pricing import priced_with
from thefrontoffice.application.season import (
    MIN_TOTAL_GAIN,
    SAFE,
    TRADES_SHOWN,
    TRADES_TRIED,
    likeliness,
    long_shot,
    plausible,
    priced,
    simulate_season,
    worth_offering,
)
from thefrontoffice.domain.errors import TradingClosedError
from thefrontoffice.domain.models import (
    Counter,
    Counters,
    Offer,
    PriceCurve,
    TeamNeeds,
    TradeMarket,
    TradeMeasure,
    TradeOption,
    TradeRank,
)
from thefrontoffice.domain.ports import CounterProvider

logger = logging.getLogger(__name__)

LIFTED: dict[TradeMeasure, float] = {"categories": 0.02, "points": 0.5}
"""How far a counter must move one of the other side's margins to be pitched as lifting it: two points of chance of
a category a week, or half a point a week at a position."""


class CounterOfferEngine:
    """Turns any CounterProvider into the counters worth sending back to an offer."""

    def __init__(
        self,
        provider: CounterProvider,
        *,
        needs: Callable[[str], list[TeamNeeds]],
        builds: Builds | None = None,
        curve: Callable[[], PriceCurve] | None = None,
    ):
        """
        Args:
            needs: every team's needs in a league, which each counter is pitched on; none where none are read.
            builds: each league's build, which your weeks are measured under; None measures every category.
            curve: how names are priced, fit across every league (`pricing.PriceCurves`); None keeps the hand-set curve.
        """
        self.builds = builds
        self.curve = curve
        self.provider = provider
        self.needs = needs

    def counters(self, league_id: str, offer: Offer) -> Counters:
        """The counters worth sending back, best first.

        Raises:
            InvalidRequestError: the offer has an empty side, or one player on both.
            TradingClosedError: the league takes no trades now.
            TeamNotFoundError, PlayerNotFoundError: as the provider raises them.
        """
        check(offer)
        build = applied(self.builds, league_id)
        market = self.provider.counter_market(league_id, offer, build=build)
        if market is None:
            raise TradingClosedError()
        market = priced_with(market, self.curve() if self.curve is not None else None)
        before = simulate_season(market.season)
        safe = before.playoffs >= SAFE
        ranked_by: TradeRank = "total" if safe else "playoffs_change"
        chances = {t.team_id: t.playoffs for t in before.teams}
        taken = [option for option in market.options if plausible(market, option, chances)]
        tried = sorted(taken, key=lambda option: -_for_you(market, option, safe))[:TRADES_TRIED]
        names = {t.team_id: t.name for t in market.season.teams}
        least = MIN_TOTAL_GAIN if market.least_total_gain is None else market.least_total_gain
        found = [
            (idea, option)
            for option in tried
            if worth_offering(idea := priced(market, before, option, names), least) and not long_shot(idea)
        ]
        found.sort(
            key=lambda pair: (
                likeliness(pair[0]),
                *((-pair[0].total, -pair[0].playoffs_change) if safe else (-pair[0].playoffs_change, -pair[0].points)),
            )
        )
        logger.info(f"{len(found)} of {len(market.options)} counters to the offer are worth sending back")
        partner = next((n for n in self.needs(league_id) if n.team_id == offer.team_id), None) if found else None
        return Counters(
            counters=[
                Counter(idea=idea, pitch=pitch(option, partner, market.measure))
                for idea, option in found[:TRADES_SHOWN]
            ],
            measure=market.measure,
            ranked_by=ranked_by,
            punted=build.punted,
        )


def _for_you(market: TradeMarket, option: TradeOption, safe: bool) -> float:
    """What a counter is tried in order of: your points a week, or once safe, over the rest of the season."""
    if not safe:
        return option.points
    return option.points * market.regular_weeks + (option.playoff_points or 0.0) * market.playoff_weeks


def pitch(option: TradeOption, needs: TeamNeeds | None, measure: TradeMeasure) -> list[str]:
    """Why the other side might take a counter, from its needs: the weak margins it lifts by `LIFTED` or more, and
    the spot it frees, where it sends more than it gets, for a player due back with nowhere to go."""
    if needs is None:
        return []
    moved = dict(option.their_margins)
    lifted = [margin for margin in needs.weak if moved.get(margin, 0.0) >= LIFTED[measure]]
    said = [f"Lifts their weak {', '.join(lifted)}"] if lifted else []
    if needs.crunch and len(option.receiving_ids) > len(option.giving_ids):
        back = needs.crunch[0]
        said.append(f"Frees a spot for {back.name}, {back.detail}")
    return said
