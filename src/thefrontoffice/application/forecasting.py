"""The week played many times over: win probability, and what each move does to it.

Generic on purpose. A provider describes its matchup — each player's range of
outcomes, whether he plays, what is already on the board, which lineup moves
to price — and this plays it out, sums each side, and counts the wins. The
engine never learns which sport it is simulating.

Every player is drawn once per simulated week, and a move reuses those same
draws: the players it does not touch roll identical dice with and without it.
So the difference between two lineups is the decision, not two different
lots of random noise — which is what makes a "+2.8% to win" worth reading.
"""

import logging
import random
from collections.abc import Mapping, Sequence
from datetime import date
from functools import lru_cache
from operator import add

from thefrontoffice.application.results import quantile, result
from thefrontoffice.domain.models import (
    Action,
    Calibration,
    CategoryMatchup,
    CategoryMove,
    Forecast,
    LineupMove,
    MarginRange,
    MatchupInput,
    Outcomes,
    PickupChance,
    PlayedMatchup,
    RangeCall,
    RangeScore,
    ScoredCategory,
    ScoreRange,
    StatLines,
    calibration,
    turned,
    urgency_rank,
)
from thefrontoffice.domain.ports import DayForecastProvider, ForecastProvider

logger = logging.getLogger(__name__)

SIMULATIONS = 10_000
"""Enough that a win chance moves by well under a point between seeds."""

WORTH_A_ROW = 0.01
"""A move the to-do list lacks earns its own row once it adds a point of win chance."""

LOSING = -0.01
"""What a move must cost the chance of winning before it is no recommendation: a point, the same margin a move
the list lacks must add to earn a row. Under it the two lineups are a coin flip the simulation cannot split."""


def simulate(matchup: MatchupInput, simulations: int = SIMULATIONS) -> Forecast:
    """Play the matchup `simulations` times, with and without each move.

    A week won on categories is played out category by category instead (`categories`).
    """
    if matchup.categories is not None:
        return categories(matchup.categories, matchup.seed, simulations)
    rng = random.Random(matchup.seed)
    everyone = (*matchup.mine, *matchup.theirs, *(o for m in matchup.moves for o in m.into))
    shared = _shared(everyone, matchup.seed, simulations)
    draws: dict[str, list[float]] = {}
    # Both lineups first, then the movers: adding a move to price never
    # changes the dice anybody already in the matchup rolls.
    for outcomes in everyone:
        if outcomes.player_id not in draws:
            draws[outcomes.player_id] = _draw(outcomes, rng, simulations, shared.get(outcomes.group))

    mine = _totals(matchup.mine, draws, simulations)
    theirs = _totals(matchup.theirs, draws, simulations)
    margins = [m - t for m, t in zip(mine, theirs, strict=True)]
    win = _win_rate(margins)

    moves = {move.key: _win_rate(_with(move, mine, theirs, draws)) for move in matchup.moves}
    # Undoing a move the lineup already makes is never the one to suggest: it was chosen on more than the range.
    open_moves = [move.key for move in matchup.moves if not move.made]
    best = max(open_moves, key=lambda key: moves[key], default="")
    return Forecast(
        win=win,
        margin=_range(margins),
        simulations=simulations,
        moves=moves,
        best_move=best if best and moves[best] > win else "",
        ranges={o.player_id: _spread(draws[o.player_id], o.games) for o in everyone if o.samples and o.games > 0},
    )


def _spread(draws: Sequence[float], games: int = 1, unit: str = "") -> ScoreRange:
    """A player's simulated weeks as his floor, median and ceiling: their 10th, 50th and 90th percentile, over
    `games` games, in `unit` where it is not the league's points."""
    ordered = sorted(draws)
    return ScoreRange(
        floor=round(quantile(ordered, 0.1), 1),
        median=round(quantile(ordered, 0.5), 1),
        ceiling=round(quantile(ordered, 0.9), 1),
        games=games,
        unit=unit,
    )


def _shared(everyone: Sequence[Outcomes], seed: int, simulations: int) -> dict[str, list[float]]:
    """One factor per group per simulated week: the part of a week a quarterback and his receivers share.

    Each group rolls its own dice, seeded by its name, so a move that brings
    a new group in leaves every other group's weeks exactly as they were.
    """
    errors = {o.group: o.shared_error for o in everyone if o.group and o.shared_error}
    factors = {}
    for group, error in errors.items():
        rng = random.Random(f"{seed}:{group}")
        factors[group] = [max(0.0, rng.gauss(1.0, error)) for _ in range(simulations)]
    return factors


def _draw(outcomes: Outcomes, rng: random.Random, simulations: int, shared: list[float] | None = None) -> list[float]:
    """His score in each simulated week: what is on the board, plus the rest of a game if he plays.

    `shared` is his group's factor for each week. Without it — a player
    ranged on his own, as tuning does — he rolls his share himself, so his
    range is the same whether or not his teammates are in the matchup.
    """
    if outcomes.games != 1:
        return _draw_games(outcomes, rng, simulations)
    # Hoisted out of the loop, which runs ten thousand times a player and a
    # page of free agents is fifty players. The dice are rolled in the same
    # order as ever, so every seed gives the answer it always gave.
    random_, choice, gauss = rng.random, rng.choice, rng.gauss
    plays, samples = outcomes.plays, outcomes.samples
    common = min(outcomes.shared_error, outcomes.projection_error) if outcomes.group else 0.0
    # His own part of the projection's error, with the shared part taken out
    # of it: variances add, so the two together are as wide as the whole was.
    error = (outcomes.projection_error**2 - common**2) ** 0.5
    floor, remaining = outcomes.floor, outcomes.remaining
    draws = []
    for i in range(simulations):
        played = random_() < plays
        game = choice(samples) if samples else 0.0
        if error:
            # The projection may be off too: one factor for his whole game,
            # around 1 so the centre holds, never below 0 so a miss is not a sign flip.
            game *= max(0.0, gauss(1.0, error))
        if common:
            game *= shared[i] if shared is not None else max(0.0, gauss(1.0, common))
        draws.append(floor + (remaining * game if played else 0.0))
    return draws


def _draw_games(outcomes: Outcomes, rng: random.Random, simulations: int) -> list[float]:
    """His week where it is several games, or none: each drawn on its own, then summed.

    Every game of every week is drawn in one call and summed a week at a
    time — a basketball week is two sides of a dozen players playing three
    or four games each, and drawing them one by one is most of a page's wait.
    Groups and a game under way are football's, and are not read here.
    """
    games, samples = outcomes.games, outcomes.samples
    if games <= 0 or not samples:
        return [outcomes.floor] * simulations
    flat = rng.choices(samples, k=simulations * games)
    weeks = [sum(flat[i : i + games]) for i in range(0, len(flat), games)]
    if outcomes.projection_error:
        gauss, error = rng.gauss, outcomes.projection_error
        weeks = [week * max(0.0, gauss(1.0, error)) for week in weeks]
    if outcomes.plays < 1.0:
        random_, plays = rng.random, outcomes.plays
        weeks = [week if random_() < plays else 0.0 for week in weeks]
    return [outcomes.floor + week for week in weeks]


def _totals(lineup: Sequence[Outcomes], draws: dict[str, list[float]], simulations: int) -> list[float]:
    totals = [0.0] * simulations
    for outcomes in lineup:
        for i, points in enumerate(draws[outcomes.player_id]):
            totals[i] += points
    return totals


def _with(move: LineupMove, mine: list[float], theirs: list[float], draws: dict[str, list[float]]) -> list[float]:
    """The margins with `move` made: the same weeks, his draws swapped for theirs."""
    margins = [m - t for m, t in zip(mine, theirs, strict=True)]
    for pid in move.out:
        if pid in draws:
            margins = [m - d for m, d in zip(margins, draws[pid], strict=True)]
    for o in move.into:
        margins = [m + d for m, d in zip(margins, draws[o.player_id], strict=True)]
    return margins


def _win_rate(margins: list[float]) -> float:
    return sum(result(m, 0.0) for m in margins) / len(margins) if margins else 0.5


def _range(margins: list[float]) -> MarginRange:
    ordered = sorted(margins)

    def at(share: float) -> float:
        return round(quantile(ordered, share), 1) if ordered else 0.0

    return MarginRange(low=at(0.1), median=at(0.5), high=at(0.9))


# ── a week won on categories ────────────────────────────────────────────


CATEGORY_SIMULATIONS = 2_000
"""Fewer weeks than a points matchup is played: each draws a box score of a dozen stats per
game rather than one number, and two thousand still settle a chance to within about a point."""


def categories(matchup: CategoryMatchup, seed: int = 0, simulations: int = CATEGORY_SIMULATIONS) -> Forecast:
    """Play a category week `simulations` times: each category's chance, and the chance of winning more of them.

    Every stat a player puts up in a simulated game comes from the same real
    game, so the stats that move together — points, threes, shots — still do.
    The margin is categories won less categories lost.
    """
    rng = random.Random(seed)
    width = len(matchup.stats)
    mine = _stat_totals(matchup.mine, matchup.board_mine, width, rng, simulations)
    theirs = _stat_totals(matchup.theirs, matchup.board_theirs, width, rng, simulations)
    index = {stat: i for i, stat in enumerate(matchup.stats)}
    margins = [0.0] * simulations
    chances = {}
    projected = {}
    for category in matchup.categories:
        ours, other = _figures(category, index, mine), _figures(category, index, theirs)
        results = [result(a, b) for a, b in zip(ours, other, strict=True)]
        chances[category.name] = sum(results) / simulations if simulations else 0.5
        margins = [m + 2 * r - 1 for m, r in zip(margins, results, strict=True)]
        ends = _median(category, ours), _median(category, other)
        if ends[0] is not None and ends[1] is not None:
            projected[category.name] = (ends[0], ends[1])
    swung = {move.key: _swung(matchup, move, mine, theirs, index) for move in matchup.moves}
    return Forecast(
        win=_win_rate(margins),
        margin=_range(margins),
        simulations=simulations,
        categories=chances,
        projected=projected,
        swung=swung,
        ranges=_valued(matchup, seed, simulations),
        stat_ranges={move.key: _by_category(matchup, move, seed, simulations) for move in matchup.moves},
    )


VALUE = "value"
"""The unit a category week's ranges are in (`StatLines.values`): the league's value, on its Value column's scale."""


def _by_category(
    matchup: CategoryMatchup, move: CategoryMove, seed: int, simulations: int
) -> dict[str, dict[str, ScoreRange]]:
    """Each player `move` moves, his games in it ranged category by category: what he adds to each counting category
    over them, turned so more is better (fewest turnovers highest). A percentage is left out: a player adds makes
    and attempts to it, not a figure of his own."""
    index = {stat: i for i, stat in enumerate(matchup.stats)}
    counted = [c for c in matchup.categories if not c.attempts]
    found: dict[str, dict[str, ScoreRange]] = {}
    for line in move.lines:
        games = abs(line.games)
        if not games or not line.samples:
            continue
        rng = random.Random(f"{seed}:{move.key}:{line.player_id}")
        picks = rng.choices(line.samples, k=simulations * games)
        weeks = [picks[i : i + games] for i in range(0, len(picks), games)]
        found[line.player_id] = {
            c.name: _spread(
                [(-1.0 if c.fewer_wins else 1.0) * sum(game[index[c.made]] for game in week) for week in weeks],
                games,
                c.name,
            )
            for c in counted
        }
    return found


def _valued(matchup: CategoryMatchup, seed: int, simulations: int) -> dict[str, ScoreRange]:
    """Each player's week in the league's value (`StatLines.values`), drawn as many weeks over from the same games
    he is simulated from — on dice of their own, so ranging him never moves a category's chance."""
    rng = random.Random(f"{seed}:ranges")
    lines = (*matchup.mine, *matchup.theirs, *(line for move in matchup.moves for line in move.lines))
    ranges: dict[str, ScoreRange] = {}
    for line in lines:
        if line.values and line.games > 0 and line.player_id not in ranges:
            week = Outcomes(line.player_id, "", 0.0, line.values, games=line.games)
            ranges[line.player_id] = _spread(_draw(week, rng, simulations), line.games, VALUE)
    return ranges


def _swung(
    matchup: CategoryMatchup,
    move: CategoryMove,
    mine: Sequence[Sequence[float]],
    theirs: Sequence[Sequence[float]],
    index: Mapping[str, int],
) -> dict[str, float]:
    """Each category's chance with `move` made: the same simulated weeks, your totals shifted by what its games
    average — a game of a player's is his samples' mean, stat by stat — so only the move differs."""
    shift = [0.0] * len(matchup.stats)
    for line in move.lines:
        if not line.samples:
            continue
        for s in range(len(shift)):
            shift[s] += line.games * sum(game[s] for game in line.samples) / len(line.samples)
    moved = [[total + shift[s] for total in totals] for s, totals in enumerate(mine)]
    chances = {}
    for category in matchup.categories:
        ours, other = _figures(category, index, moved), _figures(category, index, theirs)
        chances[category.name] = (
            sum(result(a, b) for a, b in zip(ours, other, strict=True)) / len(ours) if ours else 0.5
        )
    return chances


def _median(category: ScoredCategory, figures: Sequence[float]) -> float | None:
    """A side's median figure in `category` across the simulated weeks, the right way up again (`_figures`);
    None where no week has one — a percentage nobody attempts."""
    ordered = sorted(f for f in figures if f != float("-inf"))
    if not ordered:
        return None
    middle = quantile(ordered, 0.5)
    return 0.0 - middle if category.fewer_wins else middle  # never -0.0


def _stat_totals(
    lines: Sequence[StatLines], board: Sequence[float], width: int, rng: random.Random, simulations: int
) -> list[list[float]]:
    """Each stat's total in each simulated week, stat by stat: what is on the board, plus every game still to come."""
    totals = [[board[s] if s < len(board) else 0.0] * simulations for s in range(width)]
    for player in lines:
        if player.games <= 0 or not player.samples:
            continue
        for _ in range(player.games):
            picks = rng.choices(player.samples, k=simulations)
            for s in range(width):
                totals[s] = list(map(add, totals[s], [game[s] for game in picks], strict=True))
    return totals


def _figures(category: ScoredCategory, index: Mapping[str, int], totals: Sequence[Sequence[float]]) -> list[float]:
    """One side's figure in each simulated week, turned so that more is always better.

    A percentage with nothing attempted has no figure, which loses to any
    figure and ties with none.
    """
    made = totals[index[category.made]]
    attempts = totals[index[category.attempts]] if category.attempts else None
    sign = -1.0 if category.fewer_wins else 1.0
    places = category.places
    figures = []
    for week, value in enumerate(made):
        if attempts is not None:
            if not attempts[week]:
                figures.append(float("-inf"))
                continue
            value /= attempts[week]
        figures.append(sign * (round(value, places) if places is not None else value))
    return figures


# ── the to-do list, by the chance of winning ────────────────────────────


def ranked(actions: list[Action] | None, forecast: Forecast, matchup: MatchupInput) -> list[Action] | None:
    """The to-do list with what each move does to the chance of winning, ordered by it within each urgency.

    A move the list does not hold but the simulation rates — usually a
    riskier start when you are behind — becomes a row of its own. A
    competition with no list still has none.
    """
    if actions is None:
        return None
    names = {o.player_id: o.name for o in (*matchup.mine, *(o for m in matchup.moves for o in m.into))}
    found = priced(actions, forecast, matchup)
    listed = {(a.player_id, a.replaces) for a in found}
    # A move priced at a loss is no recommendation, however the competition reached it: the engine's own odds win.
    found = [kept for action in found if (kept := _held(action, names)) is not None]

    best = next((m for m in matchup.moves if m.key == forecast.best_move), None)
    if best is not None and forecast.moves[best.key] - forecast.win >= WORTH_A_ROW and _identity(best) not in listed:
        found.append(_odds_row(best, forecast))
    found = [_ranged(action, forecast, names) for action in found]

    return sorted(
        found,
        key=lambda a: (urgency_rank(a.urgency), -(a.win_change if a.win_change is not None else float("-inf"))),
    )


def priced(actions: Sequence[Action], forecast: Forecast, matchup: MatchupInput) -> list[Action]:
    """Each action with what it does to the chance of winning (`Action.win_change`), where the simulation played it;
    in the order given, nothing added or taken away."""
    by_move = {_identity(m): m for m in matchup.moves}
    found = []
    for action in actions:
        move = by_move.get((action.player_id, action.replaces))
        change = _change(move, forecast) if move and move.key in forecast.moves else None
        found.append(action.model_copy(update={"win_change": change}) if change is not None else action)
    return found


def losing(action: Action) -> bool:
    """Whether the simulation prices `action` at a loss (`LOSING`) or worse."""
    return action.win_change is not None and action.win_change <= LOSING


def _held(action: Action, names: Mapping[str, str]) -> Action | None:
    """`action`, unless it is priced at a loss (`losing`): then a keeper's add that would start him becomes an add
    that keeps the starter in — the roster spot is worth having, the start is not — and anything else is dropped.

    The depth add is planning, not this week's move (urgency 'later'), so it is never the inbox's add; its key is
    its own, so a verdict on the start does not land on it; and it leads with the keeper line it was labelled with
    (`Action.pickup`'s reason, its first sentence), the comparison with the drop that makes it worth a spot.
    """
    if not losing(action):
        return action
    pick, starter = names.get(action.player_id), names.get(action.replaces)
    change = action.win_change or 0.0
    if action.kind != "waiver" or action.pickup != "keeper" or not pick or not starter:
        logger.info(f"Leaving out {action.title!r}: it prices at {change:+.1%} to win")
        return None
    keeper = action.reason.split(". ", 1)[0].rstrip(".")
    return action.model_copy(
        update={
            "key": f"{action.key or action.title}:depth",
            "title": f"Add {pick}, keep starting {starter}",
            "reason": f"{keeper}. Depth, not a start: starting him over {starter} prices at {change:+.1%} to win.",
            "urgency": "later",
            "replaces": "",
            "win_change": None,
            "players": [p for p in action.players if p.player_id != action.replaces],
        }
    )


WIRE_DRAWS = 2_000
"""Weeks a free agent is ranged over: as many as a category week plays, the 10th and 90th percentile settled to a
tenth of a game's worth, in a few milliseconds a player."""


def ranged(matchup: MatchupInput, draws: int = WIRE_DRAWS) -> dict[str, ScoreRange]:
    """Each of `matchup.ranged`, his range over his games, each drawn on dice of his own (seeded by him) so a page's
    other players never move it: in the league's value where the week is won on categories, else its points."""
    unit = VALUE if matchup.categories is not None else ""
    found = {}
    for outcomes in matchup.ranged:
        if outcomes.games > 0 and outcomes.samples:
            rng = random.Random(f"{matchup.seed}:{outcomes.player_id}")
            found[outcomes.player_id] = _spread(_draw(outcomes, rng, draws), outcomes.games, unit)
    return found


def _ranged(action: Action, forecast: Forecast, names: Mapping[str, str]) -> Action:
    """A start/sit with both players' ranges (`RangeCall`), and the odds' stance where they turned it: the start
    has the lower median, his ceiling (behind) or floor (ahead) is the higher, and the simulation prices it a gain.

    Only a priced gain is turned: the ranges' rule is the simulation's in brief, so an unpriced move — a category
    week's start, chosen on categories — keeps the provider's reason, and one priced at a loss is not the start.
    """
    start, sit = forecast.ranges.get(action.player_id), forecast.ranges.get(action.replaces)
    if start is None or sit is None or action.ranges is not None:
        # A call the competition made already — a category week's start, read in the category it chases — stands.
        return action
    gains = action.win_change is not None and action.win_change > 0
    lean = turned(start, sit, forecast.win) if gains else None
    call = RangeCall(start=start, sit=sit, stance=lean)
    if lean is None:
        return action.model_copy(update={"ranges": call})
    end = "ceiling" if lean == "chase" else "floor"
    who = names.get(action.player_id, "")
    reason = f"{'Behind' if lean == 'chase' else 'Ahead'}: start {who or 'him'} for the higher {end}"
    return action.model_copy(update={"ranges": call, "reason": reason})


def _identity(move: LineupMove) -> tuple[str, str]:
    """What a single move does — who comes in, who goes out — as a to-do item names it; a made one read forward."""
    into, out = (move.into[0].player_id if move.into else "", move.out[0] if move.out else "")
    return (out, into) if move.made else (into, out)


def _change(move: LineupMove, forecast: Forecast) -> float:
    """What a move does to the chance of winning: made already, what undoing it would cost."""
    with_it = forecast.moves[move.key]
    return forecast.win - with_it if move.made else with_it - forecast.win


def _odds_row(move: LineupMove, forecast: Forecast) -> Action:
    gain = forecast.moves[move.key] - forecast.win
    return Action(
        kind="lineup",
        urgency="soon",
        key=f"odds:{move.key}",
        title=move.title,
        reason=f"Best single move for win odds: +{gain:.1%}. Projections alone wouldn't make it; his range fits this matchup.",
        player_id=move.into[0].player_id if move.into else "",
        replaces=move.out[0] if move.out else "",
        win_change=gain,
    )


def pickup_chances(forecast: Forecast, matchup: MatchupInput) -> list[PickupChance]:
    """Each player brought in by a move, at the move that does the most for the chance of winning."""
    best: dict[str, tuple[float, str]] = {}
    for move in matchup.moves:
        if move.made or not move.into or move.key not in forecast.moves:
            continue
        player_id, change = move.into[0].player_id, forecast.moves[move.key] - forecast.win
        if player_id not in best or change > best[player_id][0]:
            best[player_id] = (change, move.title)
    return [
        PickupChance(player_id=pid, win_change=change, title=title, range=forecast.ranges.get(pid))
        for pid, (change, title) in best.items()
    ]


# ── how well it predicts ────────────────────────────────────────────────


def replayed(played: Sequence[PlayedMatchup], simulations: int = SIMULATIONS) -> list[tuple[float, float]]:
    """Each matchup already played, its chance as the simulation gives it now beside what happened."""
    return [(simulate(game.matchup, simulations).win, result(game.mine, game.theirs)) for game in played]


def calibrate(played: list[PlayedMatchup], simulations: int = SIMULATIONS) -> Calibration:
    """Score the simulation on matchups already played: its chances against what happened."""
    return calibration(replayed(played, simulations))


DECILES = tuple(i / 10 for i in range(1, 10))


def score_ranges(played: list[tuple[Outcomes, float]], draws: int = 400, seed: int = 0) -> RangeScore:
    """How well each range held what its player then scored.

    Quantile loss is a proper score — no range scores better by being wider
    or narrower than the truth — so it is what settings are chosen on. The
    shares inside and outside the 10th–90th band say which way a range is wrong.
    """
    rng = random.Random(seed)
    inside = below = above = 0
    loss = 0.0
    for outcomes, actual in played:
        ordered = sorted(_draw(outcomes, rng, draws))
        quantiles = [quantile(ordered, q) for q in DECILES]
        low, high = quantiles[0], quantiles[-1]
        below += actual < low
        above += actual > high
        inside += low <= actual <= high
        loss += sum(
            (actual - q) * tau if actual >= q else (q - actual) * (1 - tau)
            for tau, q in zip(DECILES, quantiles, strict=True)
        ) / len(DECILES)
    count = len(played)
    if not count:
        return RangeScore(players=0, inside=0.0, below=0.0, above=0.0, loss=0.0)
    return RangeScore(players=count, inside=inside / count, below=below / count, above=above / count, loss=loss / count)


REMEMBERED = 16
"""Matchups whose forecast is kept, across requests: every page builds its engine afresh, a page reads
the week's chance for its header and again for the season's, and a matchup unchanged since the last
read is the same weeks played over again."""


@lru_cache(maxsize=REMEMBERED)
def remembered(matchup: MatchupInput) -> Forecast:
    """`simulate`, kept by the matchup it was given: the same inputs and seed always give the same answer.

    The forecast is shared between callers, which copy rather than change it.
    """
    return simulate(matchup)


class ForecastEngine:
    """A provider's matchup, simulated — once for as long as the matchup stays as it is (`remembered`)."""

    def __init__(self, provider: ForecastProvider):
        self.provider = provider

    def forecast(self, league_id: str) -> tuple[Forecast, MatchupInput] | None:
        """This week's forecast and the matchup it came from; None where there is no opponent."""
        matchup = self.provider.matchup_input(league_id)
        if matchup is None:
            return None
        forecast = remembered(matchup)
        return (forecast.model_copy(update={"provisional": True}) if matchup.provisional else forecast), matchup

    def day(self, league_id: str, day: date) -> tuple[Forecast, MatchupInput] | None:
        """The week played out as it stood entering `day` (`DayForecastProvider`); None where the competition cannot
        rebuild it, or there is nothing to rebuild."""
        if not isinstance(self.provider, DayForecastProvider):
            return None
        matchup = self.provider.day_matchup(league_id, day)
        return (remembered(matchup), matchup) if matchup is not None else None

    def pickups(self, league_id: str, player_ids: list[str]) -> list[PickupChance]:
        """What each of these free agents would do to this week's chance, started at his best.

        Empty where there is no opponent to play, or none of them could start.
        """
        return self.wire(league_id, player_ids)[0]

    def wire(self, league_id: str, player_ids: list[str]) -> tuple[list[PickupChance], dict[str, ScoreRange]]:
        """`pickups`, and each free agent's range over his games this week.

        A competition that prices no pickup — one there turns on the add budget as much as on the week — ranges its
        candidates instead (`MatchupInput.ranged`), in a category league's value or the league's points.
        """
        if not player_ids:
            return [], {}
        matchup = self.provider.matchup_input(league_id, candidates=player_ids)
        if matchup is None:
            return [], {}
        if matchup.ranged:
            return [], ranged(matchup)
        if not matchup.moves:
            return [], {}
        chances = pickup_chances(simulate(matchup), matchup)
        return chances, {c.player_id: c.range for c in chances if c.range is not None}

    def backtest(
        self,
        league_id: str,
        weeks: list[int],
        settings: Mapping[str, float] | None = None,
        simulations: int = SIMULATIONS,
    ) -> Calibration:
        """How well the simulation called every matchup of `weeks`, its players ranged under `settings` where given."""
        played = [game for week in weeks for game in self.provider.played_matchups(league_id, week, settings)]
        logger.info(f"Backtesting {len(played)} matchups over weeks {weeks}")
        return calibrate(played, simulations)
