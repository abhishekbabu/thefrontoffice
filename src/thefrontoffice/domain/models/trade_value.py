"""Whether a player's price is high, low or about right: sell high, hold or buy low."""

from typing import Literal

from pydantic import BaseModel, Field

MarketCall = Literal["sell_high", "hold", "buy_low"]
"""What to do with a player's price: sell while it is high, hold, or buy while it is low."""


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
