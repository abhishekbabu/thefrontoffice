"""How managers price names, fit on what they did: the trades they completed and the auctions they drafted in.

A trade completed is two managers calling its sides even, so the curve that
best explains every completed trade across every league is the one that makes
their sides most even — measured against how uneven the same sides read when
paired with another trade's other side, which keeps a flat curve that calls
everything even from winning by default. An auction draft prices names outright,
so where one is known its prices set how fast a name's price falls, and the
trades only what depth adds.

Too few trades fit nothing: the hand-set curve stands, and says so. A few pull it
only part way (`PRIOR_TRADES`), and the grid it is fit on keeps it sane.
"""

import logging
import math
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from thefrontoffice.application.weighting import fit_weights
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import DEFAULT_CURVE, PerceivedMarket, PriceCurve, TradeMarket, side_price
from thefrontoffice.domain.ports import LeagueRef

logger = logging.getLogger(__name__)

MIN_TRADES = 6
"""The fewest completed trades, across every league, a curve is fit on: fewer and two parameters chase noise."""

MIN_UNEVEN = 3
"""The fewest trades with more players on one side than one a depth share is fit on; fewer keep the default."""

PRIOR_TRADES = 10
"""How many trades' worth of weight the hand-set curve keeps: six trades move it a little over a third of the way to
their fit, forty most of it."""

MIN_PRICED = 20
"""The fewest auction prices a league's draft must carry to set the curve's spread."""

SPREADS = tuple(2.0 + 0.5 * i for i in range(13))
"""The spreads tried, 2 to 8: a top name worth from 1.6 to 7 times the one a quarter of the pool down."""

DEPTHS = tuple(round(0.25 + 0.05 * i, 2) for i in range(11))
"""The depth shares tried, a quarter to three quarters."""

FIT_TTL = timedelta(hours=6)
"""How long a fit stands before it is read again: a league completes a trade every week or two."""

MAX_PARALLEL_LEAGUES = 8


def fit_curve(markets: Sequence[PerceivedMarket], *, prior: int = PRIOR_TRADES) -> PriceCurve:
    """The curve that makes the completed trades of every league in `markets` look most even, against the same sides
    crossed between trades; its spread set by any auction's prices instead. The default where they are too few;
    `prior` is how many trades' worth of weight the hand-set curve keeps. A league's earlier seasons (`earlier`) are
    read with it."""
    seasons = [season for market in markets for season in (market, *market.earlier)]
    trades = [(first, second, season.rostered) for season in seasons for first, second in season.trade_ranks()]
    leagues = sum(1 for market in markets if any(season.trade_ranks() for season in (market, *market.earlier)))
    auction = _auction_spread(markets)
    if len(trades) < MIN_TRADES and auction is None:
        return replace(DEFAULT_CURVE, trades=len(trades), leagues=leagues)
    uneven = sum(1 for first, second, _ in trades if len(first) != len(second))
    spreads = (auction,) if auction is not None else SPREADS
    depths = DEPTHS if uneven >= MIN_UNEVEN else (DEFAULT_CURVE.depth,)
    if len(trades) < 2:
        spread, depth = spreads[0], depths[0]
    else:
        spread, depth = min(
            ((s, d) for s in spreads for d in depths),
            key=lambda sd: (
                _unevenness(trades, PriceCurve(spread=sd[0], depth=sd[1])),
                abs(sd[0] - DEFAULT_CURVE.spread),
            ),
        )
    weight = len(trades) / (len(trades) + prior)
    if auction is None:
        spread = DEFAULT_CURVE.spread + weight * (spread - DEFAULT_CURVE.spread)
    depth = DEFAULT_CURVE.depth + weight * (depth - DEFAULT_CURVE.depth)
    return PriceCurve(spread=round(spread, 2), depth=round(depth, 2), trades=len(trades), leagues=leagues, fitted=True)


def _unevenness(trades: Sequence[tuple[list[float], list[float], int]], curve: PriceCurve) -> float:
    """How uneven the completed trades read under `curve`, as a share of how uneven their sides read crossed with
    other trades': nought where every trade is dead even, near one where the curve tells them from chance not at all."""
    firsts = [side_price(first, rostered, curve) for first, _, rostered in trades]
    seconds = [side_price(second, rostered, curve) for _, second, rostered in trades]
    made = sum((a - b) ** 2 for a, b in zip(firsts, seconds, strict=True)) / len(trades)
    crossed = [(a - b) ** 2 for i, a in enumerate(firsts) for j, b in enumerate(seconds) if i != j]
    chance = sum(crossed) / len(crossed)
    return made / chance if chance else math.inf


def _auction_spread(markets: Sequence[PerceivedMarket]) -> float | None:
    """The spread an auction's prices fall by, fit across every league that drafted by auction: each price's log
    against its place down the pool, through the top price. None without one carrying `MIN_PRICED` prices."""
    points = []
    for market in markets:
        prices = sorted((price for price in market.draft_prices if price > 0), reverse=True)
        if len(prices) < MIN_PRICED:
            continue
        top = prices[0]
        points.extend((i / max(market.rostered, 1), math.log(price / top)) for i, price in enumerate(prices))
    across = sum(x * x for x, _ in points)
    if not across:
        return None
    fitted = -sum(x * y for x, y in points) / across
    return min(max(fitted, SPREADS[0]), SPREADS[-1])


def priced_with(market: TradeMarket, curve: PriceCurve | None) -> TradeMarket:
    """`market` with its names priced on `curve`; unchanged where either has nothing to price."""
    if curve is None or market.perceived is None:
        return market
    return replace(market, perceived=replace(market.perceived, curve=curve))


@dataclass(frozen=True)
class PricedLeagues:
    """One competition's leagues, as the fit reads them: how to list them, and each one's perceived market."""

    key: str
    leagues: Callable[[], Sequence[LeagueRef]]
    perceived: Callable[[str], PerceivedMarket | None]


class PriceCurves:
    """The curve fit across every league of every competition that prices names, read at most every `FIT_TTL`."""

    def __init__(
        self,
        sources: Callable[[], Sequence[PricedLeagues]],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """`sources` lists the competitions to read, built anew for each fit, so one configured since is read."""
        self._sources = sources
        self._clock = clock
        self._lock = threading.Lock()
        self._fit: tuple[datetime, PriceCurve] | None = None

    def curve(self) -> PriceCurve:
        """The curve as last fit, with the weights beside a name fit under it (`weighting.fit_weights`), fitting both
        anew where that is older than `FIT_TTL`."""
        with self._lock:
            now = self._clock()
            if self._fit is None or now - self._fit[0] > FIT_TTL:
                markets = self._markets()
                curve = fit_curve(markets)
                self._fit = (now, replace(curve, weights=fit_weights(markets, curve)))
                logger.info(f"Price curve: {self._fit[1]}")
            return self._fit[1]

    def _markets(self) -> list[PerceivedMarket]:
        """Every league's perceived market; a competition or league that will not load is left out, and said."""
        wanted: list[tuple[PricedLeagues, str]] = []
        for source in self._sources():
            try:
                wanted.extend((source, league.league_id) for league in source.leagues())
            except FrontOfficeError as e:
                logger.warning(f"Fitting prices without {source.key}'s leagues, which would not list: {e}")
        if not wanted:
            return []
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_LEAGUES, len(wanted))) as pool:
            found = list(pool.map(lambda pair: _perceived(*pair), wanted))
        return [market for market in found if market is not None]


def _perceived(source: PricedLeagues, league_id: str) -> PerceivedMarket | None:
    try:
        return source.perceived(league_id)
    except FrontOfficeError as e:
        logger.warning(f"Fitting prices without {source.key} league {league_id}, which would not load: {e}")
        return None
