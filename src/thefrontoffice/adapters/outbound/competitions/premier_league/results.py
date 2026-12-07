"""The gameweeks finished, as a mini-league holds them: what luck is read from.

A head-to-head league's fixture list carries every tie with both scores, net of
transfer hits, as it decided them; a classic league has no ties, so each
manager's gameweek is his history's points net of hits, and only all-play can be
read. Your eleven each gameweek, after the game's automatic substitutions, is
set against the best legal eleven of the same fifteen (`rules.best_lineup`), by
what each scored. The armband is judged beside it: the captain who played (or the vice where he did not) against
the best scorer of the best eleven, at the triple captain's multiple where it was played.
"""

import logging
from collections.abc import Mapping

from thefrontoffice.adapters.outbound.competitions.bench import Placed, armband, period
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
    placed = {
        p.id: Placed(player_id=str(p.id), name=p.name, value=scored(p), started=p.id in starting) for p in fifteen
    }
    found = period(gw, list(placed.values()), {str(p.id) for p in best.starters})
    worn, extra = _worn(squad, live)
    return armband(
        found,
        placed.get(worn) if worn is not None else None,
        placed.get(best.captain.id) if best.captain is not None else None,
        extra,
    )


def _worn(squad: Squad, live: Mapping[int, LiveStat]) -> tuple[int | None, int]:
    """Who wore the armband as the game scored it, and how many times over beyond once his points counted: the
    captain, or the vice where the captain did not play; twice over under the triple captain."""
    captain = next((p for p in squad.picks if p.is_captain), None)
    vice = next((p for p in squad.picks if p.is_vice_captain), None)
    extra = max(1, captain.multiplier - 1) if captain is not None else 1
    played = captain is not None and (stat := live.get(captain.element)) is not None and stat.has_played
    worn = captain if played or vice is None else vice
    return (worn.element if worn is not None else None), extra
