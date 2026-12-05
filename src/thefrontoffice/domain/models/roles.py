"""When a hurt player is due back, and whose absence a player's role hangs on: what roles and plans are dated by."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.values import Tone


class ExpectedReturn(BaseModel):
    """A hurt player's estimated return, with who estimated it, how firmly, and when.

    An estimate rather than a fact: the day is the source's, a report's own word
    can leave it open ('day-to-day', 'no timetable'), and an old estimate is
    worth less than a fresh one. All of that travels with the day, so nobody
    reads '~12 Dec' as settled.
    """

    day: date | None = Field(default=None, description="The day the source expects him back; null where it gives none.")
    firm: bool = Field(
        default=False,
        description="Whether the source stands by the day: false with no day, or where its latest word leaves it open.",
    )
    source: str = Field(description="Who estimated it, by name: 'ESPN', 'FPL'.")
    status: str = Field(default="", description="The source's own status for him: 'Out', 'Injured Reserve'.")
    word: str = Field(default="", description="The source's latest word on him, as written.")
    as_of: date | None = Field(default=None, description="The day the source last said it; null where it is undated.")
    url: str = Field(default="", description="Where the word comes from, to open; empty where none.")


RoleDirection = Literal["boosted", "behind", "leans"]
"""Which way a player's role hangs on teammates.

'boosted': he does more without them, and they are out now — work that goes back when they return.
'behind': he does more without them, and they play: he is behind them.
'leans': he does more beside them, so their absence costs him.
"""


class RoleTeammate(BaseModel):
    """A teammate a player's role hangs on, and whether and when he plays."""

    name: str
    player_id: str = Field(
        default="", description="His id on the league's platform, where he is one of its players; empty otherwise."
    )
    position: str = ""
    status: str = Field(default="", description="His injury status in the platform's words: 'O', 'Q'. Empty when fit.")
    expected_return: ExpectedReturn | None = None


class RoleDependence(BaseModel):
    """How a player's numbers move with teammates, read off the games they missed against the games they played.

    A backup is picked up the day the starter ahead of him gets hurt; the
    season already says whether the starter's work became his. This is that
    reading, typed: who, which way, the figures on each side and the games each
    rests on, and when the teammates are due back.
    """

    direction: RoleDirection
    teammates: list[RoleTeammate] = Field(description="Who missed the same games together: usually one.")
    back: bool = Field(
        description="Whether the teammates are due to play, so the figure beside them is the one that counts."
    )
    measure: str = Field(description="What the figures count, a game: 'pts', 'fpts', 'PTS'.")
    without: float | None = Field(default=None, description="His figure a game without them; null where none is read.")
    games: int = Field(default=0, description="His games without them.")
    alongside: float | None = Field(default=None, description="His figure a game beside them; null where too few.")
    alongside_games: int = 0
    label: str = Field(description="The reading's heading: 'Without Brock Bowers (TE, O)'.")
    figures: str = Field(
        description="Both sides as read, the one that counts first: '6.10/game in 3 games · 8.60 with'."
    )
    tone: Tone = "neutral"

    def note(self) -> str:
        """The heading and the figures on one line: a cell's tooltip."""
        return f"{self.label}: {self.figures}"
