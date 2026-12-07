"""The usage-trend board for a Yahoo basketball league: who holds whom, read off Yahoo; minutes and usage off Sleeper;
who started off ESPN's box scores."""

import logging
from collections.abc import Callable, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions import trends
from thefrontoffice.adapters.outbound.competitions.nba import trends as nba_trends
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.teammates import Teammate
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import reads
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.feeds import Feeds
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBASeason
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import Holder, RoleDependence, UsageTrend, UsageTrends

logger = logging.getLogger(__name__)


def board(feeds: Feeds, yahoo: YahooSource, league: YahooLeague) -> UsageTrends:
    """Your roster's trends, and the biggest rising roles on the wire and on every other roster (`trends.board`).

    Raises:
        PlatformError: the box scores, a roster or the wire would not load.
    """
    held: list[tuple[Player, Holder]] = []
    for team in yahoo.teams():
        holder: Holder = "mine" if team.is_mine else "rival"
        held.extend((p, holder) for p in yahoo.roster(team.team_key))
    held.extend((p, "free") for p in reads.wire(yahoo))
    players = {p.player_key: p for p, _ in held}
    scores = feeds.form.box_scores()
    reported = nba_trends.lineups(feeds.lineups(nba_trends.days(scores)))
    found = nba_trends.read(held, scores, _season(feeds), reported)

    def reasons(rows: Sequence[UsageTrend]) -> dict[str, RoleDependence]:
        splits = _splits(feeds, yahoo, league, list(players.values())) if rows else None
        if splits is None:
            return {}
        found = {t.player_id: trends.boosted([s.dependence() for s in splits(players[t.player_id])]) for t in rows}
        return {pid: role for pid, role in found.items() if role is not None}

    return trends.board(found, recent=nba_trends.RECENT, season=nba_trends.SEASON, reasons=reasons, watchable=True)


def _season(feeds: Feeds) -> Mapping[str, NBASeason]:
    """This season's totals by Sleeper's id; none where they will not load, which sets each player beside the window."""
    try:
        return feeds.form.season_totals(feeds.sleeper.get_nba_state().season)
    except FrontOfficeError as e:
        logger.warning(f"Setting usage trends beside the form window, this season's totals would not load: {e}")
        return {}


def _splits(
    feeds: Feeds, yahoo: YahooSource, league: YahooLeague, players: list[Player]
) -> Callable[[Player], list[Teammate]] | None:
    """Each player's teammate splits (`Feeds.splits`), read once for them all; None where they will not read, since a
    row's reason is enrichment."""
    try:
        return feeds.splits(players, reads.weights(league, yahoo), feeds.reports())
    except FrontOfficeError as e:
        logger.warning(f"Showing usage trends without their reasons, the teammate splits would not read: {e}")
        return None
