"""The trades you made, each with the call the app gave on it at the time and how both sides have scored since."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.season import OfferCall, TradeMeasure

LogMeasure = Literal["points", "value"]
"""What a side's scoring since is counted in: fantasy points, or the league's value a game where a week is won on
categories."""


class KeptVerdict(BaseModel):
    """The call on an offer when it was evaluated, kept so the trade it became can be read against it."""

    team_id: str
    giving_ids: list[str]
    receiving_ids: list[str]
    call: OfferCall
    playoffs_change: float = Field(description="What it did to your playoff chance, as priced then.")
    total: float = Field(description="Your expected gain over the rest of the season, as priced then.")
    measure: TradeMeasure = "points"
    at: datetime = Field(description="When it was evaluated, in UTC.")


class TradedSide(BaseModel):
    """One side of a trade made, and what its players have scored since it went through."""

    players: list[str]
    player_ids: list[str]
    scored: float | None = Field(
        description="What its players have scored since, in the log's measure; None until one of them has played."
    )
    games: int = Field(description="The games — or, where a week is one game, the weeks — that counts.")


class LoggedTrade(BaseModel):
    """One trade you made: when, with whom, each side since, and the call on it where it was evaluated first."""

    when: datetime = Field(description="When it went through, in UTC.")
    team_id: str
    team: str = Field(description="The other side, as the league names it.")
    gave: TradedSide
    got: TradedSide
    verdict: KeptVerdict | None = Field(
        default=None, description="The call when it was evaluated as an offer; None where it never was."
    )


class TradeLog(BaseModel):
    """Every trade you made this season, newest first."""

    trades: list[LoggedTrade] = Field(default_factory=list)
    measure: LogMeasure = "points"
