"""An offer you received, priced as a trade found is: what it does to your playoff race, your weeks, and the call.

The provider prices the players the other manager chose (`OfferProvider`), and
this plays the season out with and without them, as `MarketEngine` does a trade
it found — one seed, the same draws — so the two read alike. What is offered is
not searched, so nothing is filtered: a bad offer is priced, and called bad.

Pricing an offer keeps nothing (`evaluate`): a what-if is not history. Only an
offer weighed as received (`record`) keeps its call, for the trade log to read
the trade it becomes against.
"""

import logging
from collections.abc import Callable

from thefrontoffice.application.builds import Builds, applied
from thefrontoffice.application.pricing import priced_with
from thefrontoffice.application.season import (
    MIN_TOTAL_GAIN,
    MIN_TRADE_CHANGE,
    SAFE,
    priced,
    simulate_season,
    worth_offering,
)
from thefrontoffice.application.trade_log import KeptVerdicts
from thefrontoffice.domain.errors import InvalidRequestError, TradingClosedError
from thefrontoffice.domain.models import CategoryFit, Offer, OfferCall, OfferVerdict, PriceCurve, TradeIdea, TradeRank
from thefrontoffice.domain.ports import OfferProvider, UntouchableSource

logger = logging.getLogger(__name__)


class EvaluateOfferEngine:
    """Turns any OfferProvider into a call on an offer received."""

    def __init__(
        self,
        provider: OfferProvider,
        *,
        marks: UntouchableSource,
        verdicts: KeptVerdicts,
        builds: Builds | None = None,
        curve: Callable[[], PriceCurve] | None = None,
    ):
        """
        Args:
            marks: the manager's untouchables, which an offer asking for one is flagged on, never refused.
            verdicts: where each call on an offer received is kept (`record`), for the trade log to read.
            builds: each league's build, which your weeks are measured under; None measures every category.
            curve: how names are priced, fit across every league (`pricing.PriceCurves`); None keeps the hand-set curve.
        """
        self.builds = builds
        self.curve = curve
        self.provider = provider
        self.marks = marks
        self.verdicts = verdicts

    def evaluate(self, league_id: str, offer: Offer) -> OfferVerdict:
        """The offer priced, with the call on it.

        Raises:
            InvalidRequestError: a side is empty, or one player is on both.
            TradingClosedError: the league takes no trades now.
            TeamNotFoundError, PlayerNotFoundError: as the provider raises them.
        """
        check(offer)
        build = applied(self.builds, league_id)
        market = self.provider.offer_market(league_id, offer, build=build)
        if market is None or not market.options:
            raise TradingClosedError()
        market = priced_with(market, self.curve() if self.curve is not None else None)
        option = market.options[0]
        before = simulate_season(market.season)
        names = {t.team_id: t.name for t in market.season.teams}
        idea = priced(market, before, option, names)
        safe = before.playoffs >= SAFE
        least = MIN_TOTAL_GAIN if market.least_total_gain is None else market.least_total_gain
        call = offer_call(idea, safe=safe, least=least)
        logger.info(f"Offer from {idea.team}: {call} ({idea.playoffs_change:+.3f} playoff chance)")
        marked = self.marks.of(league_id)
        given = [name for pid, name in zip(option.giving_ids, option.giving, strict=True) if pid in marked]
        decided_by: TradeRank = "total" if safe else "playoffs_change"
        verdict = OfferVerdict(
            call=call,
            idea=idea,
            measure=market.measure,
            decided_by=decided_by,
            fit=weakest_first(option.fit),
            untouchable=given,
            punted=build.punted,
        )
        return verdict

    def record(self, league_id: str, offer: Offer) -> OfferVerdict:
        """The offer priced, as `evaluate` prices it, and its call kept as one received, replacing any earlier call on
        the same players.

        Raises:
            as `evaluate` does, keeping nothing.
        """
        verdict = self.evaluate(league_id, offer)
        self.verdicts.keep(league_id, offer, verdict)
        return verdict


def check(offer: Offer) -> None:
    """Refuse an offer with an empty side, or one player on both, before anything is priced."""
    reasons = []
    if not offer.giving_ids:
        reasons.append("giving_ids: name at least one of your players")
    if not offer.receiving_ids:
        reasons.append("receiving_ids: name at least one of theirs")
    if set(offer.giving_ids) & set(offer.receiving_ids):
        reasons.append("a player cannot be on both sides")
    if reasons:
        raise InvalidRequestError(reasons)


def offer_call(idea: TradeIdea, *, safe: bool, least: float) -> OfferCall:
    """Accept what a trade found would be offered for; decline what costs the figure the call reads; the rest is close.

    On the bubble that figure is your playoff chance, and once it is safe your
    points over the rest of the season — and a trade that loses points before
    the playoffs and in them is declined wherever you stand. The call is yours to make; whether they would take
    it is the idea's own (`TradeIdea.acceptance`), so an accept they would never agree to still says so.
    """
    if worth_offering(idea, least):
        return "accept"
    losing = idea.points < 0 and idea.playoff_points is not None and idea.playoff_points < 0
    costs = idea.total <= -least if safe else idea.playoffs_change <= -MIN_TRADE_CHANGE
    return "decline" if losing or costs else "close"


def weakest_first(fit: tuple[CategoryFit, ...]) -> list[CategoryFit]:
    """The categories you lose most often first: those are what a trade for a category is for."""
    return sorted(fit, key=lambda line: line.before)
