"""The gameweeks finished, as a mini-league holds them: what luck is read from.

A head-to-head league's fixture list carries every tie with both scores, net of
transfer hits, as it decided them; a classic league has no ties, so each
manager's gameweek is his history's points net of hits, and only all-play can be
read. Your eleven each gameweek, after the game's automatic substitutions, is
set against the best legal eleven of the same fifteen (`rules.best_lineup`), by
what each scored; the armband is left out of both, it being its own decision.
"""

import logging
from collections.abc import Mapping

from thefrontoffice.adapters.outbound.competitions.bench import Placed, period
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import best_lineup
from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLSource
from thefrontoffice.adapters.outbound.platforms.fpl.types import LiveStat, MiniLeague, Player, Squad
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import LineupPeriod, PlayedWeek, SeasonResults, TeamScore

logger = logging.getLogger(__name__)

BENCH_BOOST = "bboost"
"""The chip that scores all fifteen: a gameweek played under it left nobody on the bench."""


def season_results(client: FPLSource, entry_id: int, league: MiniLeague) -> SeasonResults:
    """Every gameweek finished, each manager's points in it, and your eleven in each against the best one.

    Raises:
        PlatformError: the table or a manager's gameweeks would not load.
    """
    rows = client.get_standings(league.id, league.is_h2h)
    finished = [gw.id for gw in client.get_gameweeks() if gw.finished]
    names = {str(row.entry): row.entry_name for row in rows}
    if league.is_h2h:
        seasons = {row.entry: client.get_h2h_season(league.id, row.entry) for row in rows}
        scores = {
            gw: [
                TeamScore(team_id=str(entry), opponent=str(tie.opponent_entry), points=tie.my_points)
                for entry, ties in seasons.items()
                if (tie := ties.get(gw)) is not None
            ]
            for gw in finished
        }
    else:
        nets = {
            row.entry: {r.event: r.points - r.transfers_cost for r in client.get_history(row.entry)} for row in rows
        }
        scores = {
            gw: [TeamScore(team_id=str(entry), points=net[gw]) for entry, net in nets.items() if gw in net]
            for gw in finished
        }
    return SeasonResults(
        mine=str(entry_id),
        names=names,
        weeks=tuple(PlayedWeek(week=gw, scores=tuple(found)) for gw, found in scores.items() if found),
        lineups=_lineups(client, entry_id, finished),
        unit="pts",
    )


def _lineups(client: FPLSource, entry_id: int, finished: list[int]) -> tuple[LineupPeriod, ...] | None:
    """Your eleven in each gameweek finished against the best one; None where any would not load."""
    if not finished:
        return ()
    try:
        catalog = client.get_players()
        live = client.get_results(finished)
        squads = {gw: client.get_squad(entry_id, gw) for gw in finished}
    except FrontOfficeError as e:
        logger.warning(f"Reading the season without your elevens, they would not load: {e}")
        return None
    return tuple(_eleven(gw, squad, catalog, live.get(gw, {})) for gw, squad in squads.items())


def _eleven(gw: int, squad: Squad, catalog: Mapping[int, Player], live: Mapping[int, LiveStat]) -> LineupPeriod:
    """One gameweek's eleven as it played, after automatic substitutions, against the best legal one."""
    came_on = {element for element, _ in squad.automatic_subs}
    went_off = {element for _, element in squad.automatic_subs}
    fifteen = [catalog[p.element] for p in squad.picks if p.element in catalog]
    starting = {p.element for p in squad.picks if p.is_starting and p.element not in went_off} | came_on
    if squad.active_chip == BENCH_BOOST:
        starting = {p.element for p in squad.picks}

    def scored(player: Player) -> float:
        return float(stat.points) if (stat := live.get(player.id)) is not None else 0.0

    best = best_lineup(fifteen, scored)
    placed = [Placed(player_id=str(p.id), name=p.name, value=scored(p), started=p.id in starting) for p in fifteen]
    return period(gw, placed, {str(p.id) for p in best.starters})
