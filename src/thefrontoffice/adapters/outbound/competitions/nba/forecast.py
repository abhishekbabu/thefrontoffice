"""This week's basketball matchup as the simulation reads it: what is on the board, and the games still to come.

The generic engine in `application/forecasting.py` plays it out; this says
what a basketball week is made of. Each player's games are his last fifteen,
drawn one at a time for every game his club has left that he would start: a
lineup is set day by day, so on a night more of a roster plays than its slots
can seat, only the best of them the league's real slots fit count
(`lineup.seated`), as the to-do list counts them. A player ruled out plays none until
the day ESPN expects him back. What a side has already scored is Yahoo's,
straight off the scoreboard.

A points league sums each game under the league's weights; a category league
keeps the whole box score of each game, so the stats that rise together —
points, threes, shots — still do in the simulation. Each of those games also
carries its value across the categories on the Value column's own scale, which
is what a category league's player range is drawn in.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.nba.lineup import chosen
from thefrontoffice.adapters.outbound.competitions.nba.model import HeadToHead, LeagueCategory, Player, WeekSide
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    CATEGORIES,
    INJURED_SLOTS,
    Category,
    amount,
    fantasy_points,
    line,
    printed,
    ruled_out,
)
from thefrontoffice.adapters.outbound.competitions.nba.week import BENCH, Today
from thefrontoffice.adapters.outbound.competitions.nba.worth import Valuer
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, ScheduledGame
from thefrontoffice.domain.errors import UnsupportedError
from thefrontoffice.domain.models import (
    Action,
    CategoryMatchup,
    CategoryMove,
    MatchupInput,
    Outcomes,
    RangeCall,
    ScoredCategory,
    ScoreRange,
    StatLines,
    chased,
)

logger = logging.getLogger(__name__)

RANKING_WEIGHTS = {"12": 1.0, "15": 1.2, "16": 1.5, "17": 3.0, "18": 3.0, "19": -1.0}
"""Yahoo's default points scoring, by stat id: in a category league, one rough worth per player to
say who starts on a night more of a roster plays than it has slots for."""

FORM_ERROR = 0.1
"""Spread of a factor on a player's whole week in a points league, for how far his last fifteen games
may be off the week to come — a new role, a coach's rotation — beyond how they varied among themselves."""

PERCENT_PLACES = 3
"""Yahoo prints a percentage '.478', and two sides level to three places tie the category."""

Games = Callable[[Player], list[NBAGameLog]]
"""A player's recent games, newest first: none for one Sleeper cannot place."""


@dataclass(frozen=True)
class Week:
    """What the rest of a week turns on, for both sides alike: who has played lately, who plays when, who is back."""

    games: Games
    left: Sequence[ScheduledGame]
    """The real games still to tip off this week."""

    returns: Mapping[str, date]
    """The day ESPN expects each injured player back, by Yahoo key."""

    weekly: bool = False
    """Lineups are set once for the week (`LeagueSettings.weekly_lineups`): today's starters play every game."""

    seed: int = 0

    lineup: tuple[str, ...] = ()
    """The league's scoring slots, one per place (`lineup.slots`); none where its settings list none, and a night
    then starts as many as either roster fills today."""

    statuses: Mapping[str, str] | None = None
    """Each player's status as the week stood, by Yahoo key, read in place of the one his roster carries — which
    is today's — for a week rebuilt after the fact; nobody kept is ruled out. None reads the roster's own."""

    def status(self, player: Player) -> str:
        """His status as this week reads it (`statuses`)."""
        return player.status if self.statuses is None else self.statuses.get(player.player_key, "")


def points(
    found: HeadToHead,
    mine: Sequence[Player],
    theirs: Sequence[Player],
    week: Week,
    weights: Mapping[str, float],
) -> MatchupInput:
    """A points week: each side's fantasy points so far, plus every game its players have left, summed under `weights`.

    Raises:
        UnsupportedError: the league weights a stat a box score here does not count.
    """
    slots = active_slots(mine, theirs)

    def side(score: WeekSide, roster: Sequence[Player]) -> tuple[Outcomes, ...]:
        sampled = {p.player_key: _scored(week.games(p), weights) for p in roster}
        counts = starts(roster, week, slots, {key: _mean(s) for key, s in sampled.items()})
        board = amount(score.points)
        return (
            Outcomes(f"board:{score.team_key}", score.name, board, (), floor=board, games=0),
            *(
                Outcomes(
                    p.player_key,
                    p.name,
                    _mean(sampled[p.player_key]) * counts.get(p.player_key, 0),
                    tuple(sampled[p.player_key]),
                    projection_error=FORM_ERROR,
                    games=counts.get(p.player_key, 0),
                )
                for p in roster
                if counts.get(p.player_key) and sampled[p.player_key]
            ),
        )

    return MatchupInput(mine=side(found.mine, mine), theirs=side(found.opponent, theirs), seed=week.seed)


def categories(
    found: HeadToHead,
    mine: Sequence[Player],
    theirs: Sequence[Player],
    week: Week,
    scored: Sequence[LeagueCategory],
    valued: Valuer | None = None,
) -> MatchupInput:
    """A category week: each side's totals so far, plus every game its players have left, box score by box score.

    With `valued` — the Value column's own valuer (`weighing.week_valuer`) — each game also carries its value, on
    that column's scale, for the player's range; without it nobody is ranged rather than ranged on another scale.

    Raises:
        UnsupportedError: the league scores a category this app cannot build from a box score.
    """
    known = {c.yahoo_stat: c for c in CATEGORIES}
    unknown = [c.name for c in scored if c.stat_id not in known]
    if unknown:
        raise UnsupportedError("This league", f"a forecast of a week scored on {', '.join(unknown)}")
    used = [known[c.stat_id] for c in scored]
    stats = tuple(dict.fromkeys(key for c in used for key in (c.made, c.attempts) if key))
    slots = active_slots(mine, theirs)

    played = {p.player_key: week.games(p) for p in (*mine, *theirs)}

    def side(roster: Sequence[Player]) -> tuple[StatLines, ...]:
        worth = {p.player_key: _mean(_scored(played[p.player_key], RANKING_WEIGHTS)) for p in roster}
        counts = starts(roster, week, slots, worth)
        return tuple(
            StatLines(
                p.player_key,
                _samples(played[p.player_key], stats),
                counts[p.player_key],
                values=_values(played[p.player_key], valued) if valued else (),
            )
            for p in roster
            if counts.get(p.player_key) and played[p.player_key]
        )

    return MatchupInput(
        mine=(),
        theirs=(),
        seed=week.seed,
        categories=CategoryMatchup(
            stats=stats,
            categories=tuple(
                ScoredCategory(
                    name=c.name,
                    made=known[c.stat_id].made,
                    attempts=known[c.stat_id].attempts,
                    fewer_wins=c.fewer_wins,
                    places=PERCENT_PLACES if known[c.stat_id].is_percentage else None,
                )
                for c in scored
            ),
            mine=side(mine),
            theirs=side(theirs),
            board_mine=board(found.mine, used, stats),
            board_theirs=board(found.opponent, used, stats),
        ),
    )


Score = Callable[[Sequence[NBAGameLog]], tuple[float, ...]]
"""A free agent's recent games, each read as one figure in the league's measure."""


def wire(
    players: Sequence[Player], week: Week, starts: Callable[[Player], int], score: Score, error: float = 0.0
) -> tuple[Outcomes, ...]:
    """Each free agent to range rather than price (`MatchupInput.ranged`): the nights he would start (`starts`),
    each drawn from his recent games as `score` reads them (`points_of`, `values_of`), his week spread by `error`
    as the rosters' are. A player who would start none, or has no game to read, is left out."""
    found = []
    for p in players:
        games, samples = starts(p), score(week.games(p))
        if games and samples:
            projected = _mean(samples) * games
            found.append(Outcomes(p.player_key, p.name, projected, samples, projection_error=error, games=games))
    return tuple(found)


def points_of(weights: Mapping[str, float]) -> Score:
    """A points league's reading of a game: his fantasy points under `weights`."""
    return lambda logs: tuple(_scored(logs, weights))


def values_of(valued: Valuer) -> Score:
    """A category league's reading of a game: its value on the Value column's scale (`_values`)."""
    return lambda logs: _values(logs, valued)


def games_left(week: Week) -> Callable[[Player], int]:
    """Every game his club has left that he could play (`_available`): where no lineup's nights can be counted."""
    nights: dict[str, list[date]] = {}
    for game in week.left:
        day = parse_day(game.date)
        if day is not None:
            for club in (game.home, game.away):
                nights.setdefault(club.upper(), []).append(day)
    return lambda p: sum(1 for day in nights.get(p.team.upper(), []) if _available(p, day, week))


def _values(logs: Sequence[NBAGameLog], valued: Valuer) -> tuple[float, ...]:
    """Each of his recent games as one figure, its value across the league's categories (`worth.category_value`);
    none where a game cannot be valued, so his range is left out rather than drawn from some of his games."""
    found = [valued(line(g.stats)) for g in logs]
    return tuple(v for v in found if v is not None) if all(v is not None for v in found) else ()


def _samples(logs: Sequence[NBAGameLog], stats: Sequence[str]) -> tuple[tuple[float, ...], ...]:
    """Each of his recent games as its figures in `stats` order."""
    return tuple(tuple(g.get(stat) for stat in stats) for g in logs)


def chase(
    item: Action,
    chances: Mapping[str, float],
    undone: Mapping[str, float],
    ranges: Mapping[str, Mapping[str, ScoreRange]],
) -> RangeCall | None:
    """A start's call in the one close category you trail in that his higher ceiling in it chases (`chased`), read
    off the week priced with the start taken back: `chances` with it, `undone` without, and each player's range in
    each category over the game it moves (`Forecast.stat_ranges`). None where no category is so chased.
    """
    start, sit = ranges.get(item.player_id), ranges.get(item.replaces)
    if not start or not sit:
        return None
    gains = {name: chance - undone[name] for name, chance in chances.items() if name in undone}
    found = chased(chances, start, sit, gains)
    if found is None:
        return None
    return RangeCall(start=start[found], sit=sit[found], stance="chase", category=found)


def undone(
    items: Sequence[Action], roster: Sequence[Player], today: Today, games: Games, stats: Sequence[str]
) -> tuple[CategoryMove, ...]:
    """Each start on the to-do list (an item that `replaces` a starter), undone, to price category by category.

    The forecast seats the best who play each night, as the start would, so a
    start is worth what taking it back costs: the bench player's game today
    off your week, and the starter's back on it where he has one today and is
    not ruled out of it.
    """
    by_key = {p.player_key: p for p in roster}
    moves = []
    for item in items:
        started, benched = by_key.get(item.player_id), by_key.get(item.replaces)
        if not item.key or started is None or benched is None:
            continue
        plays = today.game(benched.team) is not None and not ruled_out(benched.status)
        lines = (
            StatLines(started.player_key, _samples(games(started), stats), -1),
            *([StatLines(benched.player_key, _samples(games(benched), stats), 1)] if plays else []),
        )
        moves.append(CategoryMove(item.key, lines))
    return tuple(moves)


def moved(
    changes: Mapping[str, Sequence[tuple[Player, int]]], games: Games, stats: Sequence[str]
) -> tuple[CategoryMove, ...]:
    """Each change by its key, as the games it adds to your week (above nought) or takes off it (below), drawn
    from each player's own recent games: a pickup's starts in, his drop's out. A player moving no games is left out."""
    return tuple(
        CategoryMove(key, tuple(StatLines(p.player_key, _samples(games(p), stats), n) for p, n in moving if n))
        for key, moving in changes.items()
    )


def board(side: WeekSide, used: Sequence[Category], stats: Sequence[str]) -> tuple[float, ...]:
    """One side's totals so far, in `stats` order, from the figures Yahoo prints: a percentage's from its makes over attempts.

    A figure not yet printed — a dash before the first game — is nothing scored.
    """
    return _totals(side.stats, used, stats)


def entering(
    matchup: MatchupInput,
    days: Sequence[tuple[Sequence[Player], Sequence[Player]]],
    scored: Sequence[LeagueCategory],
) -> MatchupInput:
    """A category week as it stood entering the first of `days`: what each side's starters put up on every one of
    them (each a pair of rosters as slotted that day, yours then theirs, each player with his line from it) taken off
    its totals so far. Unchanged in a points week."""
    found = matchup.categories
    if found is None:
        return matchup
    known = {c.yahoo_stat: c for c in CATEGORIES}
    used = [known[c.stat_id] for c in scored if c.stat_id in known]

    stats = found.stats

    def less(totals: Sequence[float], rosters: Sequence[Sequence[Player]]) -> tuple[float, ...]:
        played = [_totals(p.line.stats, used, stats) for roster in rosters for p in roster if _active(p)]
        return tuple(max(0.0, t - sum(line[i] for line in played)) for i, t in enumerate(totals))

    return replace(
        matchup,
        categories=replace(
            found,
            board_mine=less(found.board_mine, [mine for mine, _ in days]),
            board_theirs=less(found.board_theirs, [theirs for _, theirs in days]),
        ),
    )


def _totals(figures: Mapping[str, str], used: Sequence[Category], stats: Sequence[str]) -> tuple[float, ...]:
    """The printed `figures` as totals in `stats` order: a percentage's makes and attempts from the 'made/att' beside it."""
    totals: dict[str, float] = {}
    for category in used:
        made, taken = printed(figures, category)
        totals[category.made] = made
        if category.is_percentage:
            totals[category.attempts] = taken
    return tuple(totals.get(stat, 0.0) for stat in stats)


def active_slots(*rosters: Sequence[Player]) -> int:
    """How many players a side starts on a night: the most active slots either roster fills today.

    Read off the rosters, which every league sets the same way; a slot left
    empty on both is one nobody is counted in.
    """
    return max((sum(1 for p in roster if _active(p)) for roster in rosters), default=0)


def _active(player: Player) -> bool:
    """Whether he is in today's lineup: slotted, and neither benched nor on an injured slot."""
    return bool(player.slot) and player.slot != BENCH and player.slot not in INJURED_SLOTS


def starts(roster: Sequence[Player], week: Week, slots: int, worth: Mapping[str, float]) -> dict[str, int]:
    """How many of the games left each player would start, by Yahoo key: on each night, the best who play that
    the league's slots seat (`Week.lineup`), or the best `slots` where it lists none.

    Each night is filled best first: a player starts where the lineup seats
    him beside those already in, so a third centre on a night with one C slot
    and the Util taken sits however good he is. Nobody on an injured slot
    plays, and nobody ruled out until the day ESPN expects him back. Where
    lineups are set for the week, today's starters play every game they have
    and nobody else any; where no roster fills a slot today, every player who
    plays counts.
    """
    nights: dict[date, set[str]] = {}
    for game in week.left:
        day = parse_day(game.date)
        if day is not None:
            nights.setdefault(day, set()).update(club.upper() for club in (game.home, game.away) if club)
    counts: dict[str, int] = {}
    able = [p for p in roster if _active(p)] if week.weekly else [p for p in roster if p.slot not in INJURED_SLOTS]
    cap = 0 if week.weekly else slots
    for day, clubs in sorted(nights.items()):
        playing = [p for p in able if p.team.upper() in clubs and _available(p, day, week)]
        playing.sort(key=lambda p: worth.get(p.player_key, 0.0), reverse=True)
        for player in chosen(playing, week.lineup) if cap and week.lineup else playing[: cap or len(playing)]:
            counts[player.player_key] = counts.get(player.player_key, 0) + 1
    return counts


def _available(player: Player, day: date, week: Week) -> bool:
    """Whether he can play on `day`: not ruled out (`Week.status`), or ruled out with ESPN expecting him back by then."""
    if not ruled_out(week.status(player)):
        return True
    back = week.returns.get(player.player_key)
    return back is not None and back <= day


def _scored(games: Sequence[NBAGameLog], weights: Mapping[str, float]) -> list[float]:
    """Each game's fantasy points under `weights`.

    Raises:
        UnsupportedError: `weights` names a stat a box score here does not count.
    """
    scored = []
    for game in games:
        value = fantasy_points(line(game.stats), weights)
        if value is None:
            raise UnsupportedError("This league", "a forecast of points weighting a stat no box score here counts")
        scored.append(value)
    return scored


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0
