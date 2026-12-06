"""The trades you made, as every competition logs them: who moved each way, and what each side has scored since.

Each competition says which trades its league reports and how a player's
scoring since one is read — a week's fantasy points from its matchups in
football, a game's value in the league's scoring in basketball — and this
says how they become the log: each side summed, newest trade first.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from thefrontoffice.domain.models import LoggedTrade, LogMeasure, TradedSide, TradeLog


@dataclass(frozen=True)
class Made:
    """One trade your team made, as the league reports it."""

    when: datetime
    """When it went through, aware."""
    team_id: str
    """The other side."""
    gave: tuple[str, ...]
    got: tuple[str, ...]
    """Who moved each way, by the platform's player id."""


Scored = Callable[[str, Made], tuple[float, int]]
"""What a player has scored since a trade went through, in the log's measure, and over how many games."""


def logged(
    made: Sequence[Made],
    *,
    measure: LogMeasure,
    team: Callable[[str], str],
    name: Callable[[str], str],
    scored: Scored,
) -> TradeLog:
    """Each trade with both sides' scoring since, newest first.

    A side's figure is its players' together, whoever they have played for
    since: a player cut after the trade still counts against what it cost. A
    side none of whose players has played since has no figure, not a zero.
    """

    def side(trade: Made, ids: tuple[str, ...]) -> TradedSide:
        each = [scored(pid, trade) for pid in ids]
        games = sum(played for _, played in each)
        return TradedSide(
            players=[name(pid) for pid in ids],
            player_ids=list(ids),
            scored=sum(points for points, _ in each) if games else None,
            games=games,
        )

    trades = [
        LoggedTrade(
            when=trade.when,
            team_id=trade.team_id,
            team=team(trade.team_id),
            gave=side(trade, trade.gave),
            got=side(trade, trade.got),
        )
        for trade in sorted(made, key=lambda t: t.when, reverse=True)
    ]
    return TradeLog(trades=trades, measure=measure)
