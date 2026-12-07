"""A player's season in this league: who holds him, where he was drafted, and every move since; and your trades.

Read when his drawer opens, never for a page: a season of transactions is a
request a week, and only one player at a time is asked about. Each move
names the team that made it, since "dropped" alone does not say whose
mistake it was.
"""

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from thefrontoffice.adapters.outbound.competitions.nfl.league import activity_rows
from thefrontoffice.adapters.outbound.competitions.nfl.model import LeagueMove, NFLSource, Team
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.trade_log import Made, logged
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.models import ActivityRow, MoveLog, Stat, TeamRef, TradeLog

logger = logging.getLogger(__name__)

FREE_AGENT = "Free agent"
"""Whose roster a player nobody holds is on."""

COMMISSIONER = "commissioner"
"""Sleeper's kind for a move the league's commissioner made on a team's behalf."""


def owner(state: Week, player_id: str) -> str:
    """The team holding him, by its manager's name, or "Free agent"."""
    holder = _holder(state, player_id)
    return state.team_name(holder) if holder else FREE_AGENT


def owner_id(state: Week, player_id: str) -> str:
    """The roster holding him, by its id; empty for a free agent."""
    holder = _holder(state, player_id)
    return str(holder.roster_id) if holder else ""


def _holder(state: Week, player_id: str) -> Team | None:
    return next((team for team in state.rosters if player_id in team.player_ids), None)


def _season_moves(client: NFLSource, state: Week, leaving: str) -> Mapping[int, Sequence[LeagueMove]]:
    """Every completed move in the league this season, by week; a week that would not load is logged as left out
    of `leaving` and skipped, so what the rest say is still read."""
    batch = client.get_transactions_bulk(state.league.league_id, list(range(1, state.week + 1)))
    for week, error in batch.failures.items():
        logger.warning(f"Leaving week {week} out of {leaving}: {error}")
    return batch.values


def moves(client: NFLSource, state: Week, player_id: str) -> list[ActivityRow]:
    """Each move this season he was part of, oldest first, as the league's activity shows it.

    The same rows, so one opens the same drawer from his page as from the
    league's. A week whose moves would not load is left out rather than
    failing the drawer: the rest of the record is still true.
    """
    by_roster = {team.roster_id: team for team in state.rosters}
    found = _season_moves(client, state, "a player's history")
    involved = [t for ts in found.values() for t in ts if _involves(t, player_id)]
    return [row for _, row in sorted(activity_rows(involved, state, by_roster), key=lambda pair: pair[0])]


def season(client: NFLSource, state: Week) -> MoveLog:
    """Every completed move in the league this season, oldest first, as the league's activity shows each.

    A week whose moves would not load is left out, as `moves` leaves one out: the
    profiles count a little less rather than none. A commissioner's move is left
    out too: it is the league's office acting, not the manager whose roster it moved.
    """
    by_roster = {team.roster_id: team for team in state.rosters}
    found = _season_moves(client, state, "the league's move log")
    moved = [t for ts in found.values() for t in ts if t.kind != COMMISSIONER]
    return MoveLog(
        moves=[row for _, row in sorted(activity_rows(moved, state, by_roster), key=lambda pair: pair[0])],
        weeks=max(1, state.week),
        teams=[
            TeamRef(
                team_id=str(team.roster_id),
                name=state.team_name(team),
                is_mine=team.roster_id == state.roster.roster_id,
            )
            for team in state.rosters
        ],
    )


def drafted(client: NFLSource, state: Week, player_id: str) -> list[Stat]:
    """Where the league's draft took him, "Undrafted", or nothing where the league has no draft."""
    return _drafted(client, state, player_id, {team.roster_id: team for team in state.rosters})


def _drafted(client: NFLSource, state: Week, player_id: str, by_roster: Mapping[int, Team]) -> list[Stat]:
    """Where the league's draft took him, or nothing where it did not, or has no draft."""
    if not state.league.draft_id:
        return []
    try:
        picks = client.get_draft_picks(state.league.draft_id)
    except PlatformError as e:
        logger.warning(f"Leaving the draft out of a player's history: {e}")
        return []
    pick = next((p for p in picks if p.player_id == player_id), None)
    if pick is None:
        return [Stat(label="Draft", value="Undrafted")]
    teams = state.league.total_rosters or 1
    in_round = pick.pick_no - (pick.round - 1) * teams
    return [
        Stat(
            label="Draft",
            value=f"Round {pick.round}, pick {in_round} ({_ordinal(pick.pick_no)} overall) by {_team(pick.roster_id, state, by_roster)}",
        )
    ]


def trades(client: NFLSource, state: Week) -> TradeLog:
    """Every trade your team made this season, each side's fantasy points since in the weeks after its own.

    A trade lands between weeks' lineups, so the week it went through is
    left out of both sides: what counts is from the next week on, the week
    being played included as it stands. A week whose moves or matchups would
    not load is left out, as `moves` leaves one out.
    """
    league_id, mine = state.league.league_id, state.roster.roster_id
    weeks: dict[Made, int] = {}
    for week, moved in _season_moves(client, state, "the trade log").items():
        for t in moved:
            partner = next((rid for rid in t.roster_ids if rid != mine), None)
            if t.kind != "trade" or mine not in t.roster_ids or partner is None:
                continue
            trade = Made(
                when=datetime.fromtimestamp(t.when / 1000, UTC),
                team_id=str(partner),
                gave=tuple(pid for pid, rid in t.adds.items() if rid != mine),
                got=tuple(pid for pid, rid in t.adds.items() if rid == mine),
            )
            weeks[trade] = week
    since = list(range(min(weeks.values(), default=state.week) + 1, state.week + 1))
    points: dict[int, dict[str, float]] = {}
    if weeks and since:
        scores = client.get_matchups_bulk(league_id, since)
        for week, error in scores.failures.items():
            logger.warning(f"Leaving week {week}'s points out of the trade log: {error}")
        points = {
            week: {pid: score for side in sides for pid, score in side.players_points.items()}
            for week, sides in scores.values.items()
        }

    def scored(player_id: str, trade: Made) -> tuple[float, int]:
        lines = [scores[player_id] for w, scores in points.items() if w > weeks[trade] and player_id in scores]
        return sum(lines), len(lines)

    teams = {str(team.roster_id): state.team_name(team) for team in state.rosters}
    return logged(
        list(weeks),
        measure="points",
        team=lambda rid: teams.get(rid, f"Roster {rid}"),
        name=lambda pid: meta.name if (meta := state.players.get(pid)) else pid,
        scored=scored,
    )


def _involves(move: LeagueMove, player_id: str) -> bool:
    return player_id in move.adds or player_id in move.drops


def _team(roster_id: int, state: Week, by_roster: Mapping[int, Team]) -> str:
    team = by_roster.get(roster_id)
    return state.team_name(team) if team else f"Roster {roster_id}"


def _ordinal(n: int) -> str:
    """'1st', '22nd', '113th'."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
