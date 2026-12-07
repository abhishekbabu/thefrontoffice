"""How the app's calls held up: each week's chance against the result, and the moves and trades it suggested
against what followed. Pure over what was kept, alike in every competition: a week won on points or on
categories differs only in which fields its records fill."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.calibration import Calibration, calibration
from thefrontoffice.domain.models.decisions import LoggedMove
from thefrontoffice.domain.models.league import Outcome
from thefrontoffice.domain.models.trade_log import LoggedTrade, LogMeasure, TradeLog
from thefrontoffice.domain.models.trade_value import MarketCall
from thefrontoffice.domain.models.week import CategoryLine, WeekResult

RESULT: dict[Outcome, float] = {"won": 1.0, "drawn": 0.5, "lost": 0.0}
"""A result as a chance is scored against it: a draw counts half, as the chance counts a tie."""

LEAD: dict[str, float] = {"mine": 1.0, "even": 0.5, "theirs": 0.0}

WIDTH = 0.1
"""How far apart the chances are bucketed: '20–30%'."""

THIN = 10
"""Settled weeks below which one league's calibration is too thin to read alone, and every league's is pooled."""


class KeptForecast(BaseModel):
    """One week's chance as first forecast, kept so the week's result can be read against it — or, `replayed`,
    the week rebuilt as it stood before it began and simulated after the fact."""

    week: int
    win: float = Field(description="The chance of winning the week, a tie counting half.")
    categories: dict[str, float] = Field(
        default_factory=dict, description="Each category's chance, in a week won on categories; empty otherwise."
    )
    at: datetime = Field(description="When it was forecast, aware UTC.")
    result: float | None = Field(default=None, description="1 won, 0 lost, a half drawn; None until settled.")
    category_results: dict[str, float] = Field(
        default_factory=dict, description="Each category's result the same way, once settled; empty otherwise."
    )
    begun: bool | None = Field(
        default=None,
        description=(
            "Whether any of the week had been played when it was forecast: a chance priced on part of the week "
            "already in. None where that was not noted."
        ),
    )
    replayed: bool = Field(
        default=False,
        description=(
            "A hindcast, not the call as made: the week rebuilt as it stood before it began, from what was known "
            "then, and simulated after the fact."
        ),
    )

    def settled(self, result: WeekResult, lines: Sequence[CategoryLine]) -> KeptForecast:
        """This forecast with the week's result, and each category's it gave a chance on."""
        return self.model_copy(
            update={
                "result": RESULT[result.outcome],
                "category_results": {
                    line.name: LEAD[line.lead] for line in lines if line.lead and line.name in self.categories
                },
            }
        )


CallKind = Literal["streamer", "trade", "market"]
"""What a graded call was: an add for the week's games, a trade made, or a player's price called high or low."""

MARKET_WAIT = timedelta(weeks=4)
"""How long after a price is called it is graded: long enough that the few games the call read are all behind his
figure then, in a sport played weekly as in one played nightly, and soon enough to still be this season."""


class ReplayedWeek(BaseModel):
    """One finished week's matchups, replayed after the fact as they stood before kickoff: each chance the
    simulation gives now beside the result, 1 won, 0 lost, a half drawn."""

    week: int
    calls: list[tuple[float, float]] = Field(default_factory=list)
    yours: KeptForecast | None = Field(
        default=None, description="Your own matchup's, settled and `replayed`; None where you played nobody."
    )


class KeptMarketCall(BaseModel):
    """A call on a player's price as first made, kept so his figure weeks later can be read against it."""

    player_id: str
    player: str
    call: MarketCall
    then: float = Field(description="What he gave a game over his last few games when it was called.")
    measure: str = Field(description="What the figures count, a game: 'pts', 'value'.")
    at: datetime = Field(description="When it was first called, aware UTC.")
    later: float | None = Field(
        default=None, description="The same figure `MARKET_WAIT` or more after; None until it is read."
    )


class GradedCall(BaseModel):
    """One call the manager acted on, and whether it went the way it was made for."""

    kind: CallKind
    title: str = Field(description="As it was listed: 'Add Ware, drop Clarke'; a trade's sides: 'Kyrie → Ware'.")
    week: int | None = Field(default=None, description="The round it was made in, where the league numbers them.")
    at: datetime = Field(description="When it was made, aware UTC.")
    hit: bool | None = Field(
        default=None,
        description=(
            "A streamer: whether a category it was added for was won — the week, where a week is won on points. "
            "A trade: whether you are ahead since. None until that can be read."
        ),
    )
    categories: list[str] = Field(
        default_factory=list, description="A streamer's categories it was added for that were won."
    )
    since: float | None = Field(
        default=None, description="A trade's net since: what you got less what you gave, in `measure`."
    )
    measure: LogMeasure | None = Field(default=None, description="What a trade's net counts: points, or value.")


class CallGrade(BaseModel):
    """One kind of call, counted: how many were made, how many can be read yet, how many went right."""

    kind: CallKind
    made: int
    graded: int
    hits: int


class ProjectedGame(BaseModel):
    """One game of a player's, beside what the source projected for it before it was played."""

    player_id: str
    player: str
    position: str = Field(description="As the league lists him: 'RB'; empty where it lists none.")
    week: int | None = Field(default=None, description="The round it was played in, where the source numbers them.")
    projected: float
    scored: float


class ProjectionMiss(BaseModel):
    """How far a projection source missed over a set of games: one position's, or one player's."""

    label: str = Field(description="The position, or the player's name.")
    player_id: str = Field(default="", description="The player's id, for a player's row; empty for a position's.")
    games: int
    miss: float = Field(description="The mean of how far each game fell from its projection, in the league's scoring.")
    lean: float = Field(description="Scored over projected, less one: +0.12 where games ran 12% over the projection.")


class ProjectionErrors(BaseModel):
    """How a league's projection source has fared on your players since its projections were kept."""

    source: str = Field(description="Whose projections they are: 'Sleeper'.")
    games: int
    positions: list[ProjectionMiss] = Field(default_factory=list, description="By position, furthest miss first.")
    players: list[ProjectionMiss] = Field(
        default_factory=list, description="By player, furthest lean either way first."
    )


class Accuracy(BaseModel):
    """How good the app's calls have been in one league, from what it kept."""

    since: datetime | None = Field(default=None, description="When the earliest record was kept; None before any.")
    weeks: Calibration | None = Field(
        default=None,
        description="Each week's chance against its result; None where the league's weeks are not forecast.",
    )
    categories: Calibration | None = Field(
        default=None, description="Each category's chance against its result; None outside a week won on categories."
    )
    grades: list[CallGrade] = Field(default_factory=list, description="One line per kind of call made.")
    calls: list[GradedCall] = Field(default_factory=list, description="Every call graded, newest first.")
    projections: ProjectionErrors | None = Field(
        default=None, description="How the projections fared on your players; None where the league keeps none."
    )
    pooled: Calibration | None = Field(
        default=None,
        description=(
            "Every settled week of every league forecast, pooled: shown where this league's own buckets are too "
            "thin (`THIN`). None otherwise."
        ),
    )
    pooled_leagues: int = Field(default=0, description="The leagues `pooled` is drawn from.")
    replayed: Calibration | None = Field(
        default=None,
        description=(
            "Every finished week's matchups replayed after the fact, not the calls as made: what the live chances "
            "cannot yet show early on. None where the league's weeks cannot be rebuilt."
        ),
    )
    history: list[KeptForecast] = Field(
        default_factory=list,
        description=(
            "Each week `weeks` and `categories` read, newest first: the call as kept, or the week `replayed` where "
            "no call was kept before it began."
        ),
    )


def week_history(kept: Sequence[KeptForecast], replayed: Sequence[KeptForecast]) -> list[KeptForecast]:
    """Each week's chance as the record reads it, oldest first: the call kept where it was made before the week
    began, else the week replayed where it can be — before keeping began, or where the first call came mid-week —
    else the call kept. A call whose start was not noted stands as made."""
    calls = {f.week: f for f in kept}
    replays = {f.week: f for f in replayed}
    found = []
    for week in sorted(calls.keys() | replays.keys()):
        call, replay = calls.get(week), replays.get(week)
        if call is not None and (call.begun is not True or replay is None):
            found.append(call)
        elif replay is not None:
            found.append(replay)
    return found


def calibrate_weeks(kept: Sequence[KeptForecast]) -> Calibration:
    """Every settled week's chance against its result."""
    return calibration([(f.win, f.result) for f in kept if f.result is not None], WIDTH)


def calibrate_categories(kept: Sequence[KeptForecast]) -> Calibration | None:
    """Every settled category's chance against its result; None where no week was forecast by category."""
    if not any(f.categories for f in kept):
        return None
    return calibration(
        [(f.categories[name], won) for f in kept for name, won in f.category_results.items() if name in f.categories],
        WIDTH,
    )


def grade_streamers(moves: Sequence[LoggedMove], kept: Sequence[KeptForecast]) -> list[GradedCall]:
    """Each streamer added, against the week it was for: one added for categories is right where any of them
    was won, one in a week won on points where the week was. Ungraded until that week is settled."""
    weeks = {f.week: f for f in kept}
    graded = []
    for move in moves:
        if move.pickup != "streamer" or move.made_at is None:
            continue
        found = weeks.get(move.week) if move.week is not None else None
        won = [c for c in move.swings if found and found.category_results.get(c) == 1.0]
        hit = None
        if found is not None and found.result is not None:
            hit = bool(won) if move.swings else found.result == 1.0
        graded.append(
            GradedCall(kind="streamer", title=move.title, week=move.week, at=move.made_at, hit=hit, categories=won)
        )
    return graded


def net(trade: LoggedTrade) -> float | None:
    """What you got less what you gave since; None until either side has played. A side yet to play has given
    you nothing, so once the other has it counts as none."""
    if trade.got.scored is None and trade.gave.scored is None:
        return None
    return (trade.got.scored or 0.0) - (trade.gave.scored or 0.0)


def grade_trades(log: TradeLog) -> list[GradedCall]:
    """Each trade made, right where you are ahead since; ungraded until a side has played."""
    graded = []
    for trade in log.trades:
        since = net(trade)
        graded.append(
            GradedCall(
                kind="trade",
                title=f"{', '.join(trade.gave.players)} → {', '.join(trade.got.players)}",
                at=trade.when,
                hit=since > 0 if since is not None else None,
                since=since,
                measure=log.measure,
            )
        )
    return graded


def grades(calls: Sequence[GradedCall]) -> list[CallGrade]:
    """Each kind of call made, counted, in the order kinds first appear."""
    kinds = list(dict.fromkeys(call.kind for call in calls))
    return [
        CallGrade(
            kind=kind,
            made=sum(call.kind == kind for call in calls),
            graded=sum(call.kind == kind and call.hit is not None for call in calls),
            hits=sum(call.kind == kind and call.hit is True for call in calls),
        )
        for kind in kinds
    ]


def miss_and_lean(games: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """How far a source's projections landed from `games` (each what he scored and what it projected), on average,
    and which way: its lean, scored over projected less one, so +0.1 reads 10% low. One the drawer's record and the
    accuracy page read alike; `games` is never empty."""
    projected = sum(p for _, p in games)
    return (
        sum(abs(scored - p) for scored, p in games) / len(games),
        sum(scored for scored, _ in games) / projected - 1 if projected else 0.0,
    )


def _miss(label: str, games: Sequence[ProjectedGame], player_id: str = "") -> ProjectionMiss:
    miss, lean = miss_and_lean([(g.scored, g.projected) for g in games])
    return ProjectionMiss(label=label, player_id=player_id, games=len(games), miss=miss, lean=lean)


def projection_errors(source: str, games: Sequence[ProjectedGame]) -> ProjectionErrors:
    """`source`'s misses over `games`, by position and by player; a game projected nothing counts for nothing."""
    played = [g for g in games if g.projected > 0]
    positions: dict[str, list[ProjectedGame]] = {}
    players: dict[str, list[ProjectedGame]] = {}
    for game in played:
        positions.setdefault(game.position, []).append(game)
        players.setdefault(game.player_id, []).append(game)
    return ProjectionErrors(
        source=source,
        games=len(played),
        positions=sorted(
            (_miss(position, found) for position, found in positions.items() if position),
            key=lambda m: m.miss,
            reverse=True,
        ),
        players=sorted(
            (_miss(found[0].player, found, pid) for pid, found in players.items()),
            key=lambda m: abs(m.lean),
            reverse=True,
        ),
    )


def grade_market(calls: Sequence[KeptMarketCall]) -> list[GradedCall]:
    """Each price called, against his figure `MARKET_WAIT` later: a sell is right where it fell, a buy where it
    rose. Ungraded until that figure is read."""
    graded = []
    for kept in calls:
        if kept.call == "hold":
            continue
        since = kept.later - kept.then if kept.later is not None else None
        hit = None if since is None else since < 0 if kept.call == "sell_high" else since > 0
        graded.append(
            GradedCall(
                kind="market",
                title=f"{'Sell' if kept.call == 'sell_high' else 'Buy'} {kept.player}",
                at=kept.at,
                hit=hit,
                since=since,
                measure="points" if kept.measure == "pts" else "value",
            )
        )
    return graded


def calibrate_replay(weeks: Sequence[ReplayedWeek]) -> Calibration:
    """Every replayed matchup's chance against its result."""
    return calibration([call for week in weeks for call in week.calls], WIDTH)
