"""FPL's fixture ticker as a schedule grid: every club's next gameweeks, at FPL's own difficulty.

A column is a gameweek; a club with no match in one has a blank, a club with
two a double. Each match is rated as FPL rates it for that side (1 the
easiest, 5 the hardest), which is what the game's own ticker shows, and a row
sums it over the gameweeks shown, with its blanks and doubles beside.
"""

from collections import Counter
from collections.abc import Iterable, Sequence

from thefrontoffice.adapters.outbound.competitions import schedule_grid
from thefrontoffice.adapters.outbound.platforms.fpl.types import Fixture, Gameweek, Player
from thefrontoffice.domain.models import GridGame, GridPeriod, GridRow, GridStrength, ScheduleGrid, Tone

AHEAD = 6
"""Gameweeks the ticker shows: the one asked for and five after it."""

SCALE = 5
"""FPL's difficulty runs 1 (easiest) to 5 (hardest)."""


def tone(difficulty: int) -> Tone:
    """FPL's own colours, in words: 1-2 easy, 4-5 hard, 3 neither."""
    return "good" if difficulty <= 2 else "warning" if difficulty >= 4 else "neutral"


def strength(difficulty: int) -> list[GridStrength]:
    """One match's difficulty for the side playing it, against every position at once (FPL rates no other)."""
    if difficulty <= 0:
        return []
    return [GridStrength(rank=difficulty, scale=SCALE, detail=f"FDR {difficulty}", tone=tone(difficulty))]


def ticker(
    gameweeks: Sequence[Gameweek],
    fixtures: Iterable[Fixture],
    clubs: Iterable[str],
    squads: tuple[Sequence[Player], Sequence[Player]] = ((), ()),
) -> ScheduleGrid:
    """`gameweeks` as a grid: every club in `clubs` a row, its matches each gameweek at FPL's difficulty for its side,
    the players of yours (and of your head-to-head opponent's) on it, and its difficulty, blanks and doubles."""
    periods = [GridPeriod(key=str(g.id), label=f"GW{g.id}", title=g.name) for g in gameweeks]
    at = {g.id: i for i, g in enumerate(gameweeks)}
    found = [(at[f.event], f) for f in fixtures if f.event is not None and f.event in at]
    mine, theirs = Counter(p.team for p in squads[0]), Counter(p.team for p in squads[1])
    rows = schedule_grid.rows(
        periods,
        [(i, f.home, f.away) for i, f in found],
        lambda club: [],
        {club: (mine[club], theirs[club]) for club in {*mine, *theirs}},
        clubs,
    )
    rows = [_rated(row, found) for row in rows]
    counts = {
        schedule_grid.DIFFICULTY.label: schedule_grid.difficulty,
        schedule_grid.BLANKS.label: schedule_grid.blanks,
        schedule_grid.DOUBLES.label: schedule_grid.doubles,
    }
    return ScheduleGrid(
        period="gameweek",
        periods=periods,
        rows=schedule_grid.with_figures(rows, counts),
        figures=[schedule_grid.DIFFICULTY, schedule_grid.BLANKS, schedule_grid.DOUBLES],
        numbered=True,
        idle="blank",
    )


def _rated(row: GridRow, found: Sequence[tuple[int, Fixture]]) -> GridRow:
    """`row` with each of its games rated as FPL rates it for this club: a match is rated per side, so the rating goes
    on the club's own game, its doubles each rated apart, in the order the games were laid out."""
    ratings: dict[int, list[int]] = {}
    for i, f in found:
        if f.home.upper() == row.club:
            ratings.setdefault(i, []).append(f.home_difficulty)
        elif f.away.upper() == row.club:
            ratings.setdefault(i, []).append(f.away_difficulty)

    def rate(i: int, n: int, game: GridGame) -> GridGame:
        rated = ratings.get(i, [])
        return game.model_copy(update={"strength": strength(rated[n] if n < len(rated) else 0)})

    games = [[rate(i, n, game) for n, game in enumerate(period)] for i, period in enumerate(row.games)]
    return row.model_copy(update={"games": games})
