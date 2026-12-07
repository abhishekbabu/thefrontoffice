"""Whether a player's price is high, low or about right: sell high, hold or buy low."""

from typing import Literal

from pydantic import BaseModel, Field, computed_field

MarketCall = Literal["sell_high", "hold", "buy_low"]
"""What to do with a player's price: sell while it is high, hold, or buy while it is low."""

Trend = Literal["up", "down", "flat"]
"""Which way his last few games run against his season: over it, under it, or level."""

MARKET_WORDS: dict[MarketCall, str] = {"sell_high": "Sell high", "hold": "Hold", "buy_low": "Buy low"}
"""Each call as a page says it."""

FORM_WORDS: dict[MarketCall, str] = {"sell_high": "Peaking", "hold": "Steady", "buy_low": "Slumping"}
"""Each call as information, while the league takes no trades: what his run is, with nothing to do about it."""


class MarketRead(BaseModel):
    """The call on a player's price, with the figures it rests on, a game in his league's scoring.

    Never projections alone: his recent games against his season and the
    season before, and whether his role is one a teammate's return ends.
    """

    call: MarketCall
    recent: float = Field(description="What he gave a game over his last few games.")
    season: float = Field(description="What he gave a game this season.")
    prior: float | None = Field(default=None, description="What he gave a game last season; null where unread.")
    inflated: bool = Field(
        default=False, description="Whether his role is one he has only while a teammate is out, with a return dated."
    )
    measure: str = Field(description="What the figures count, a game: 'pts', 'value'.")
    trend: Trend = Field(
        default="flat", description="Which way his last few games run against his season, by the call's own margin."
    )
    strong: bool = Field(
        default=False,
        description="Whether the call is one to act on rather than a lean: a run twice the margin a call needs, or a "
        "dated role and a hot run agreeing. A roster flags only these.",
    )
    trading: bool = Field(
        default=True,
        description="Whether the league takes trades now; while it does not, the call is said as form (`FORM_WORDS`).",
    )

    @computed_field
    @property
    def label(self) -> str:
        """The call in words: 'Sell high', or while trades are closed his form: 'Peaking'."""
        return (MARKET_WORDS if self.trading else FORM_WORDS)[self.call]

    @computed_field
    @property
    def reasons(self) -> str:
        """The figures behind the call: '24.1 pts lately · 18.0 season · 17.2 last season · role ends when a
        teammate returns'."""
        parts = [f"{self.recent:.1f} {self.measure} lately", f"{self.season:.1f} season"]
        if self.prior is not None:
            parts.append(f"{self.prior:.1f} last season")
        if self.inflated:
            parts.append("role ends when a teammate returns")
        return " · ".join(parts)
