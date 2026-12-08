"""Shopping one of your players: the trades giving him, with every team or one, each called as an offer would be.

The provider searches the trades giving him that your weeks come out ahead on (`ShopProvider`). This plays each
out against the season as `MarketEngine` plays a trade it found — one seed, the same draws — keeps those the other
side might take (no long shot on names or weeks, `judge`), and calls each as `EvaluateOfferEngine` calls an offer
received, so a target reads the same as the offer it becomes. Each is pitched from the other side's needs, as a
counter is.
"""

import logging
from collections.abc import Callable

from thefrontoffice.application.builds import Builds, applied
from thefrontoffice.application.counters import pitch
from thefrontoffice.application.offers import offer_call, weakest_first
from thefrontoffice.application.pricing import priced_with
from thefrontoffice.application.season import (
    MIN_TOTAL_GAIN,
    SAFE,
    TRADES_TRIED,
    likeliness,
    long_shot,
    plausible,
    priced,
    simulate_season,
)
from thefrontoffice.domain.errors import TradingClosedError
from thefrontoffice.domain.models import OfferCall, PriceCurve, Shopping, ShopTarget, TeamNeeds, TradeIdea, TradeRank
from thefrontoffice.domain.ports import ShopProvider, UntouchableSource

logger = logging.getLogger(__name__)

TARGETS_SHOWN = 8
"""The targets a shop lists: one a team at most a few times over, which past this is a list nobody reads."""

CALL_ORDER: dict[OfferCall, int] = {"accept": 0, "close": 1, "decline": 2}


class ShopEngine:
    """Turns any ShopProvider into the targets for one of your players."""

    def __init__(
        self,
        provider: ShopProvider,
        *,
        marks: UntouchableSource,
        needs: Callable[[str], list[TeamNeeds]],
        builds: Builds | None = None,
        curve: Callable[[], PriceCurve] | None = None,
    ) -> None:
        """
        Args:
            marks: the manager's untouchables, which are never shopped.
            needs: every team's needs in a league, which each target is pitched on; none where none are read.
            builds: each league's build, which your weeks are measured under; None measures every category.
            curve: how names are priced, fit across every league (`pricing.PriceCurves`); None keeps the hand-set curve.
        """
        self.builds = builds
        self.curve = curve
        self.provider = provider
        self.marks = marks
        self.needs = needs

    def shop(self, league_id: str, player_id: str, team_id: str | None = None) -> Shopping:
        """The targets for `player_id`, accepts first, each best for you first; with `team_id`, that team's only.

        Raises:
            TradingClosedError: the league takes no trades now.
            TeamNotFoundError, PlayerNotFoundError: as the provider raises them.
        """
        if player_id in self.marks.of(league_id):
            return Shopping(player_id=player_id, untouchable=True)
        build = applied(self.builds, league_id)
        market = self.provider.shop_market(league_id, player_id, team_id, build=build)
        if market is None:
            raise TradingClosedError()
        market = priced_with(market, self.curve() if self.curve is not None else None)
        before = simulate_season(market.season)
        safe = before.playoffs >= SAFE
        ranked_by: TradeRank = "total" if safe else "playoffs_change"
        chances = {t.team_id: t.playoffs for t in before.teams}
        least = MIN_TOTAL_GAIN if market.least_total_gain is None else market.least_total_gain
        taken = [option for option in market.options if plausible(market, option, chances, gaining=False)]
        names = {t.team_id: t.name for t in market.season.teams}
        needs = {n.team_id: n for n in self.needs(league_id)} if taken else {}
        targets: dict[tuple[str, ...], ShopTarget] = {}
        for option in taken[:TRADES_TRIED]:
            idea = priced(market, before, option, names)
            if long_shot(idea):
                continue
            target = ShopTarget(
                call=offer_call(idea, safe=safe, least=least),
                idea=idea,
                fit=weakest_first(option.fit),
                pitch=pitch(option, needs.get(option.team_id), market.measure),
            )
            # Two ways to get the same player are one target: the better for you stands.
            kept = targets.get(option.receiving_ids)
            if kept is None or _order(target, safe) < _order(kept, safe):
                targets[option.receiving_ids] = target
        shown = sorted(targets.values(), key=lambda target: _order(target, safe))[:TARGETS_SHOWN]
        logger.info(f"Shopping {player_id}: {len(shown)} targets of {len(market.options)} trades found")
        return Shopping(
            player_id=player_id,
            player=_named(shown[0].idea, player_id) if shown else "",
            targets=shown,
            measure=market.measure,
            ranked_by=ranked_by,
            punted=build.punted,
        )


def _order(target: ShopTarget, safe: bool) -> tuple[int, int, float, float]:
    """Accepts first, the likelier to be taken first among them, then on the figure that matters where you stand:
    points once safe, the playoff chance before."""
    idea = target.idea
    figures = (-idea.total, -idea.playoffs_change) if safe else (-idea.playoffs_change, -idea.points)
    return (CALL_ORDER[target.call], likeliness(idea), *figures)


def _named(idea: TradeIdea, player_id: str) -> str:
    """The shopped player's name, as the trade lists him."""
    return next((name for pid, name in zip(idea.giving_ids, idea.giving, strict=True) if pid == player_id), "")
