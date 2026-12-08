"""This week's matchup as the simulation reads it: each starter's range, and the moves worth pricing.

The generic engine in `application/forecasting.py` plays it out; this says
what football's week is made of — whose game is under way and how far, who
is questionable, which bench and waiver starts are legal. Also the same for a
week already played, which is what the simulation is scored and tuned on.
"""

import logging
from collections.abc import Callable, Sequence

from thefrontoffice.adapters.outbound.competitions.nfl import bracket, evidence, outcomes
from thefrontoffice.adapters.outbound.competitions.nfl.actions import Item
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import LineupChange, fits
from thefrontoffice.adapters.outbound.competitions.nfl.model import (
    LeagueRules,
    Matchup,
    NFLSource,
    Projection,
    Team,
    by_club,
)
from thefrontoffice.adapters.outbound.competitions.nfl.rules import (
    FANTASY_POSITIONS,
    SEASON_WEEKS,
    bracket_round,
    ruled_out,
)
from thefrontoffice.adapters.outbound.competitions.nfl.week import (
    Scoreboard,
    Week,
    left_in,
    pairings,
    projections_for,
)
from thefrontoffice.domain.models import LineupMove, MatchupInput, Outcomes, PlayedMatchup

logger = logging.getLogger(__name__)

SCORED_FROM = 3.0
"""Projected points below which a player is nobody's start, and his range not worth scoring."""


class Forecasts:
    """Matchups ready to simulate, for this week and for weeks already played.

    Holds last season's games once read: they shape every position's spread,
    are the same all season, and are the largest fetch in a forecast.
    """

    def __init__(self, client: NFLSource):
        self.client = client
        self._previous: dict[str, evidence.Evidence] = {}

    def last_season(self, season: str, league: LeagueRules) -> evidence.Evidence:
        """Last season's games, for the shape of each position's spread. Without the weeks that will not load."""
        scoring = league.scoring_format
        key = f"{season}:{league.league_id}"
        if key not in self._previous:
            try:
                previous = str(int(season) - 1)
            except ValueError as e:
                logger.warning(f"Shaping ranges without last season: {e}")
                lines = []
            else:
                lines = evidence.season_lines(
                    self.client.get_nfl_game_lines(
                        previous, list(range(1, SEASON_WEEKS + 1)), FANTASY_POSITIONS, scoring, league.scoring_rules
                    ).values
                )
            self._previous[key] = evidence.gather(lines, scoring)
        return self._previous[key]

    def matchup(
        self, state: Week, scoreboard: Scoreboard, opponent: Team, to_do: Sequence[Item], seeded: int
    ) -> MatchupInput:
        """This week's matchup: the lineup the app recommends against theirs, and the moves worth pricing.

        Yours is the one the to-do list's swaps make (`settled`): the chance
        of winning is the chance of the advice. Each of those swaps is priced
        by what undoing it would cost (`undone`); the other moves are every
        single start the rest of your bench allows — the simulation finds the
        one a projection would not — and every waiver pickup the list names.
        A player a swap benched is offered back only as that swap's undoing.
        """
        outcome = self._outcomes(state, scoreboard)
        started = scoreboard.started(state)
        lineup = settled(state, started)
        starting = {p.player_id for p in lineup}
        bench = [p for p in state.bench if p.player_id not in starting]
        moves = (
            undone(open_changes(state, started), outcome)
            + starts(state, lineup, bench, outcome, started)
            + pickups(state, to_do, outcome)
        )
        return MatchupInput(
            mine=_side(lineup, outcome) + _carried(state, state.roster.roster_id),
            theirs=_theirs(state, opponent, outcome) + _carried(state, opponent.roster_id),
            moves=moves,
            seed=seeded,
        )

    def wire(
        self, state: Week, scoreboard: Scoreboard, opponent: Team, candidates: Sequence[str], seeded: int
    ) -> MatchupInput:
        """This week's matchup with every legal start of each of these free agents, priced as if already claimed.

        Priced against the lineup your bench would already make: against the
        one as set, a free agent is credited with filling a slot a bench
        player fills anyway.
        """
        outcome = self._outcomes(state, scoreboard)
        started = scoreboard.started(state)
        lineup = settled(state, started)
        wire = [state.projections[pid] for pid in candidates if pid in state.projections and pid not in state.owned]
        moves = starts(state, lineup, wire, outcome, started)
        return MatchupInput(
            mine=_side(lineup, outcome) + _carried(state, state.roster.roster_id),
            theirs=_theirs(state, opponent, outcome) + _carried(state, opponent.roster_id),
            moves=moves,
            seed=seeded,
        )

    def _outcomes(self, state: Week, scoreboard: Scoreboard) -> Callable[[Projection], Outcomes]:
        """Each player's week as a range: shaped by his games, and by how far into it his own game is."""
        status = {club: game.status for club, game in by_club(scoreboard.games(state).get(state.week, [])).items()}
        board = scoreboard.board(state)
        live = scoreboard.live(state)
        spread = outcomes.spreads(state.evidence, pool_from=self.last_season(state.season, state.league))

        def outcome(player: Projection) -> Outcomes:
            return outcomes.outcomes(
                player,
                spread,
                status=status.get(player.team, ""),
                scored=live.scored(player.player_id, player.team) or 0.0,
                left=left_in(board[player.team]) if player.team in board else outcomes.UNDER_WAY,
            )

        return outcome

    def played_week(
        self, league: LeagueRules, week: int
    ) -> tuple[evidence.Evidence, evidence.Evidence, list[tuple[Projection, float]]]:
        """A finished week's players, for scoring ranges: what was known before it, and what each scored.

        Every player who took the field and was projected at least a few
        points — the ones a range is ever drawn for — paired with his actual
        score. What was known is the games before it alone, so nothing a
        range is scored against shaped it.

        Raises:
            PlatformError: the week itself would not load — scored on no games
                at all, any settings would look perfect.
        """
        season = league.season
        lines = self.client.get_nfl_game_lines(
            season, list(range(1, week + 1)), FANTASY_POSITIONS, league.scoring_format, league.scoring_rules
        )
        that_week = evidence.gather(lines.value(week), league.scoring_format)
        before = evidence.gather(
            [line for w, played in lines.values.items() if w < week for line in played], league.scoring_format
        )
        last = self.last_season(season, league)
        projections = self.client.get_projections(
            season, week, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
        )
        played = [
            (projections[pid], games[0])
            for pid, games in that_week.games.items()
            if pid in projections and projections[pid].points >= SCORED_FROM
        ]
        return before, last, played

    def played_matchups(
        self,
        league: LeagueRules,
        week: int,
        settings: outcomes.RangeSettings,
        seeded: Callable[[object], int],
        mine: int | None = None,
    ) -> list[PlayedMatchup]:
        """Every matchup of `week`, rebuilt as it stood before kickoff, with how it ended; the one roster `mine`
        played in marked yours, from its side.

        As it stood: that week's projections and starters, and only the games
        played before it — a range shaped by the week being predicted would
        be the answer leaking into the question.
        """
        season = league.season
        projections = self.client.get_projections(
            season, week, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
        )
        players = self.client.get_nfl_players()
        earlier = list(range(1, week))
        lines = evidence.season_lines(
            self.client.get_nfl_game_lines(
                season, earlier, FANTASY_POSITIONS, league.scoring_format, league.scoring_rules
            ).values
        )
        spread = outcomes.spreads(
            evidence.gather(lines, league.scoring_format),
            settings,
            pool_from=self.last_season(season, league),
        )

        def side(entry: Matchup) -> tuple[Outcomes, ...]:
            return tuple(
                outcomes.outcomes(p, spread, settings=settings)
                for p in projections_for(entry.starters, projections, players)
            )

        played = []
        drawn = bracket.read(self.client, league.league_id) if bracket_round(league, week) else None
        entries = bracket.paired(self.client.get_matchups(league.league_id, week), league, drawn, week)
        for first, second in pairings(entries):
            seeded_as = seeded(first.matchup_id)
            ours, other = (second, first) if second.roster_id == mine else (first, second)
            played.append(
                PlayedMatchup(
                    week=week,
                    matchup=MatchupInput(mine=side(ours), theirs=side(other), seed=seeded_as),
                    mine=ours.points,
                    theirs=other.points,
                    yours=ours.roster_id == mine,
                )
            )
        return played


def _side(players: Sequence[Projection], outcome: Callable[[Projection], Outcomes]) -> tuple[Outcomes, ...]:
    return tuple(outcome(p) for p in players)


def _carried(state: Week, roster_id: int) -> tuple[Outcomes, ...]:
    """The playoff round's earlier weeks as points already on the board: a two-week round is won on its total."""
    points = state.carried.get(roster_id, 0.0)
    if not points:
        return ()
    return (Outcomes(f"carried:{roster_id}", "Round so far", points, (), floor=points, remaining=0.0),)


def _theirs(state: Week, opponent: Team, outcome: Callable[[Projection], Outcomes]) -> tuple[Outcomes, ...]:
    """Who they start, as their lineup is set: an empty slot scores nothing and has no range."""
    return _side(projections_for(opponent.starter_ids, state.projections, state.players), outcome)


def open_changes(state: Week, started: set[str]) -> list[LineupChange]:
    """The swaps to the best lineup that can still be made: neither player's game has kicked off."""
    return [
        change
        for change in state.changes
        if change.start.team not in started and (change.bench is None or change.bench.team not in started)
    ]


def settled(state: Week, started: set[str]) -> list[Projection]:
    """Your starters once the bench has made every swap it still can: the lineup the app recommends,
    and the one a pickup has to beat."""
    starters = [slot.player for slot in state.lineup if slot.player]
    for change in open_changes(state, started):
        out = change.bench.player_id if change.bench else None
        starters = [p for p in starters if p.player_id != out] + [change.start]
    return starters


def undone(made: Sequence[LineupChange], outcome: Callable[[Projection], Outcomes]) -> tuple[LineupMove, ...]:
    """Each swap the recommended lineup already makes, written as its undoing (see `LineupMove.made`)."""
    return tuple(
        LineupMove(
            key=f"{change.start.player_id}<{change.bench.player_id if change.bench else ''}",
            title=f"Start {change.bench.name} over {change.start.name}"
            if change.bench
            else f"Leave {change.slot} empty",
            out=(change.start.player_id,),
            into=(outcome(change.bench),) if change.bench else (),
            made=True,
        )
        for change in made
    )


def starts(
    state: Week,
    starters: Sequence[Projection],
    players: Sequence[Projection],
    outcome: Callable[[Projection], Outcomes],
    started: set[str],
) -> tuple[LineupMove, ...]:
    """Every single start of one of `players` into `starters` that leaves a legal lineup, among players not yet locked.

    A lineup is a set of starters, so a swap is one in and one out — legal
    if the new set fills the slots any way at all. Hall for Bernard is one,
    though Hall cannot play Bernard's WR slot: the flex slides across.
    The same for a bench player and a free agent: who he is does not
    change which lineups he makes.
    """
    slots = state.league.starting_slots
    eligible = [p for p in players if p.team not in started and not ruled_out(p.injury_status) and p.opponent]
    moves = []
    for candidate in eligible:
        if len(starters) < len(slots) and fits(slots, [*starters, candidate]):
            moves.append(
                LineupMove(
                    key=f"{candidate.player_id}>",
                    title=f"Start {candidate.name} in empty slot",
                    out=(),
                    into=(outcome(candidate),),
                )
            )
        for out in starters:
            if out.team in started:
                continue
            lineup = [p for p in starters if p.player_id != out.player_id] + [candidate]
            if fits(slots, lineup):
                moves.append(
                    LineupMove(
                        key=f"{candidate.player_id}>{out.player_id}",
                        title=f"Start {candidate.name} over {out.name}",
                        out=(out.player_id,),
                        into=(outcome(candidate),),
                    )
                )
    return tuple(moves)


def pickups(state: Week, to_do: Sequence[Item], outcome: Callable[[Projection], Outcomes]) -> tuple[LineupMove, ...]:
    """The pickups that start this week — filling a hole, or replacing a starter they outscore — priced as if claimed.

    Only those: a bye warning names your own starter, and a breakout is a
    stash for the bench — priced as a start, either would be a player
    added to a full lineup, which no move can do.
    """
    moves = []
    for item in to_do:
        action = item.action
        projection = state.projections.get(action.player_id)
        if not item.starts_now or projection is None:
            continue
        moves.append(
            LineupMove(
                key=f"{action.player_id}>{action.replaces}",
                title=action.title,
                out=(action.replaces,) if action.replaces else (),
                into=(outcome(projection),),
            )
        )
    return tuple(moves)
