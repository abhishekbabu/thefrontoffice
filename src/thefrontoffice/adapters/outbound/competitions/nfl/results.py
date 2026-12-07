"""The regular season played, as the league's weekly matchups hold it: what luck is read from.

Each week's matchups carry every team's points, whom it played, the lineup it set
and what each of its players scored, so one read a week gives both the all-play
record and your lineup against the best one: the same solver that sets this
week's lineup (`lineup.optimal_lineup`), weighing each player by what he scored.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from thefrontoffice.adapters.outbound.competitions.bench import Placed, period
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import optimal_lineup
from thefrontoffice.adapters.outbound.competitions.nfl.model import Matchup, NFLSource
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week, pairings, weeks_played
from thefrontoffice.domain.models import LineupPeriod, PlayedWeek, SeasonResults, TeamScore


@dataclass(frozen=True)
class _Scored:
    """A player as a finished week reads him: his position and what he scored, as a `Projection` for the solver."""

    player_id: str
    name: str
    position: str
    points: float
    team: str = ""
    opponent: str = ""
    injury_status: str = ""
    stats: Mapping[str, float] = field(default_factory=dict)


def season_results(client: NFLSource, state: Week) -> SeasonResults:
    """Every regular-season week finished before the one being played, and your lineup in each.

    Raises:
        PlatformError: a week's matchups would not load.
    """
    league = state.league
    end = league.playoff_week_start or state.week
    weeks = [week for week in weeks_played(state.week, state.is_regular_season) if week < end]
    batch = client.get_matchups_bulk(league.league_id, weeks) if weeks else None
    played = {week: batch.value(week) for week in weeks} if batch is not None else {}
    mine = str(state.roster.roster_id)
    lineups = tuple(
        _lineup(state, week, entry)
        for week, entries in played.items()
        for entry in entries
        if str(entry.roster_id) == mine and entry.players_points
    )
    return SeasonResults(
        mine=mine,
        names={str(team.roster_id): state.team_name(team) for team in state.rosters},
        weeks=tuple(PlayedWeek(week=week, scores=_scores(entries)) for week, entries in played.items() if entries),
        lineups=lineups,
        unit="pts",
        median=league.median_game,
    )


def _scores(entries: Sequence[Matchup]) -> tuple[TeamScore, ...]:
    """Each team's points, beside whom it played; a team with nobody that week counts for all-play alone."""
    against: dict[int, str] = {}
    for home, away in pairings(entries):
        against[home.roster_id], against[away.roster_id] = str(away.roster_id), str(home.roster_id)
    return tuple(
        TeamScore(team_id=str(e.roster_id), opponent=against.get(e.roster_id, ""), points=e.points) for e in entries
    )


def _lineup(state: Week, week: int, entry: Matchup) -> LineupPeriod:
    """The lineup you set in `week` against the best one from the players you held, by what each scored.

    Nobody in a reserve or taxi slot could have started: Sleeper keeps no week's
    slots, so those are the roster's today, less anyone you did start that week.
    """
    started = set(entry.starters) - {""}
    reserved = set(state.roster.reserve_ids) - started
    players = [
        _Scored(
            player_id=pid,
            name=info.name if (info := state.players.get(pid)) else pid,
            position=info.position if info else "",
            points=points,
        )
        for pid, points in entry.players_points.items()
        if pid not in reserved
    ]
    best = optimal_lineup(state.league.starting_slots, players, rank=lambda p: p.points)
    chosen = {slot.player.player_id for slot in best if slot.player is not None}
    placed = [
        Placed(player_id=p.player_id, name=p.name, value=p.points, started=p.player_id in started) for p in players
    ]
    return period(week, placed, chosen)
