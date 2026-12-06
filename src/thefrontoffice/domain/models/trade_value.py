"""Whether a player's price is high, low or about right: sell high, hold or buy low."""

from typing import Literal

from pydantic import BaseModel, Field, computed_field

MarketCall = Literal["sell_high", "hold", "buy_low"]
"""What to do with a player's price: sell while it is high, hold, or buy while it is low."""

MARKET_WORDS: dict[MarketCall, str] = {"sell_high": "Sell high", "hold": "Hold", "buy_low": "Buy low"}
"""Each call as a page says it."""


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

    @computed_field
    @property
    def label(self) -> str:
        """The call in words: 'Sell high'."""
        return MARKET_WORDS[self.call]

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
