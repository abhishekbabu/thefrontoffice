"""When a hurt player is due back, as the source that said it put it: what a player's role and a plan are dated by."""

from datetime import date

from pydantic import BaseModel, Field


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
