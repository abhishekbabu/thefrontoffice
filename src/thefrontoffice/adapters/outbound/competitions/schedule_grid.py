"""The schedule grid's policy, whatever the sport: rows of clubs from the period's games, and what each row counts.

A competition hands this its periods (days, weeks, gameweeks), the games in
each and how hard each opponent is; this lays them out a row per club and
counts what holds in any sport — games, the periods fewer clubs play in, back
to back days, a run through the league's marked periods, a difficulty total,
blanks and doubles. Which figures a grid shows is the competition's choice.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from statistics import mean, median

from thefrontoffice.adapters.outbound.competitions.matchups import Defense, Matchup
from thefrontoffice.domain.models import GridFigure, GridGame, GridPeriod, GridRow, GridStrength, Stat

Fixture = tuple[int, str, str]
"""One real game: the index of its period, then the home club and the away club."""

Strengths = Callable[[str], list[GridStrength]]
"""How hard each club is to face, by the club."""

OFF_NIGHTS = GridFigure(label="Off", hint="Games in a period fewer clubs play in than usual")
BACK_TO_BACKS = GridFigure(label="B2B", hint="Games the day after another", lower_is_better=True)
DIFFICULTY = GridFigure(
    label="Σ", hint="Difficulty summed over the periods shown; lower is easier", lower_is_better=True
)
BLANKS = GridFigure(label="Blank", hint="Periods without a game", lower_is_better=True)
DOUBLES = GridFigure(label="×2", hint="Periods with two games")
BYES = GridFigure(label="Bye", hint="Weeks without a game", lower_is_better=True)


def held(mine: Iterable[str], theirs: Iterable[str] = ()) -> dict[str, tuple[int, int]]:
    """Each club's rostered players, yours then theirs, from each side's players' clubs: what `rows` marks a row
    with. Upper-cased as `rows` keys its clubs, so a platform's casing never loses a count."""
    yours, others = Counter(club.upper() for club in mine), Counter(club.upper() for club in theirs)
    return {club: (yours[club], others[club]) for club in {*yours, *others}}


def rows(
    periods: Sequence[GridPeriod],
    fixtures: Iterable[Fixture],
    strength: Strengths,
    held: Mapping[str, tuple[int, int]] | None = None,
    clubs: Iterable[str] = (),
    by_period: Sequence[Strengths] | None = None,
) -> list[GridRow]:
    """A row per club with a game among `fixtures` (and per club in `clubs`, playing or not), alphabetical, with its
    games in each period and the rostered players each side has on it (`held`, yours then theirs). Each opponent is
    read by `strength`, or by its period's own in `by_period` where the ranks differ week to week."""
    held = held or {}
    games: dict[str, list[list[GridGame]]] = defaultdict(lambda: [[] for _ in periods])
    for club in clubs:
        _ = games[club.upper()]
    for at, home, away in fixtures:
        if not 0 <= at < len(periods):
            continue
        home, away = home.upper(), away.upper()
        read = by_period[at] if by_period is not None else strength
        games[home][at].append(GridGame(opponent=away, home=True, strength=read(away)))
        games[away][at].append(GridGame(opponent=home, home=False, strength=read(home)))
    return [
        GridRow(club=club, yours=held.get(club, (0, 0))[0], theirs=held.get(club, (0, 0))[1], games=found)
        for club, found in sorted(games.items())
    ]


def off(periods: Sequence[GridPeriod], found: Sequence[GridRow]) -> list[GridPeriod]:
    """`periods`, each marked off where fewer clubs play in it than in the median period with any game. Strictly
    fewer, so a run of even periods has none; a period nobody plays is not one, it has nothing to stream."""
    playing = [sum(1 for row in found if row.games[i]) for i in range(len(periods))]
    usual = median([n for n in playing if n]) if any(playing) else 0
    return [p.model_copy(update={"off": 0 < n < usual}) for p, n in zip(periods, playing, strict=True)]


def off_nights(row: GridRow, periods: Sequence[GridPeriod]) -> int:
    """A row's games in off periods."""
    return sum(len(games) for games, period in zip(row.games, periods, strict=True) if period.off)


def back_to_backs(row: GridRow, days: Sequence[date]) -> int:
    """A row's games played the day after another of its own, `days` being the periods' days in order."""
    played = [day for day, games in zip(days, row.games, strict=True) if games]
    return sum(1 for before, after in zip(played, played[1:], strict=False) if (after - before).days == 1)


def difficulty(row: GridRow) -> int:
    """A row's difficulty summed over every game it plays (each game's rank against every position)."""
    return sum(_overall(game) or 0 for games in row.games for game in games)


def blanks(row: GridRow) -> int:
    """A row's periods without a game."""
    return sum(1 for games in row.games if not games)


def doubles(row: GridRow) -> int:
    """A row's periods with two games or more."""
    return sum(1 for games in row.games if len(games) > 1)


RUN_EASY = 1 / 3
RUN_HARD = 2 / 3
"""Where a run's mean rank must sit, as a share of the scale, to read as easy or as hard."""


def run(row: GridRow, periods: Sequence[GridPeriod], position: str = "") -> Stat | None:
    """A row's run through the marked periods in a word, by its games' mean rank against `position` (every one at
    once when empty): 'easy' in the softest third of the scale, 'hard' in the toughest, else 'mixed'. None where no
    period is marked or it has no ranked game in them."""
    ranked = [
        (strength.rank, strength.scale)
        for games, period in zip(row.games, periods, strict=True)
        if period.mark
        for game in games
        for strength in game.strength
        if strength.position == position
    ]
    if not ranked:
        return None
    share = mean((rank - 1) / max(scale - 1, 1) for rank, scale in ranked)
    if share <= RUN_EASY:
        return Stat(label="Run", value="easy", tone="good")
    if share >= RUN_HARD:
        return Stat(label="Run", value="hard", tone="warning")
    return Stat(label="Run", value="mixed", tone="neutral")


def with_figures(found: Sequence[GridRow], figures: Mapping[str, Callable[[GridRow], int]]) -> list[GridRow]:
    """`found`, each row carrying its value for each of `figures`, by label."""
    return [
        row.model_copy(update={"figures": {label: count(row) for label, count in figures.items()}}) for row in found
    ]


def matchup_strengths(
    allowed: Mapping[tuple[str, str], Matchup],
    defenses: Mapping[str, Defense],
    positions: Sequence[str],
    basis: str = "",
) -> Strengths:
    """How hard each club is to face from the defense-vs-position ranks (`matchups`): against every position at once
    (`defenses`), then against each of `positions` it has a record at. `basis` says, after each, what a rank is read
    as of where it is not the period's own: 'rank as of W14'."""

    def said(detail: str) -> str:
        return f"{detail} · {basis}" if basis else detail

    def strength(club: str) -> list[GridStrength]:
        found = []
        if (overall := defenses.get(club)) is not None:
            found.append(
                GridStrength(
                    rank=overall.rank, scale=overall.defenses, detail=said(overall.describe()), tone=overall.tone
                )
            )
        for position in positions:
            if (m := allowed.get((club, position))) is not None:
                found.append(
                    GridStrength(
                        position=position, rank=m.rank, scale=m.defenses, detail=said(m.allowed_to()), tone=m.tone
                    )
                )
        return found

    return strength


def _overall(game: GridGame) -> int | None:
    return next((s.rank for s in game.strength if not s.position), None)
