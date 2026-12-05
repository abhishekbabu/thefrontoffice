"""The free agents the manager is watching, in one league: who the to-do list flags once his role opens."""

from pydantic import BaseModel, Field


class Watchlist(BaseModel):
    """The players the manager starred on the wire, by id, in the order starred."""

    player_ids: list[str] = Field(default_factory=list)


class WatchMark(BaseModel):
    """Starring one player, or clearing his star, as the page sends it."""

    player_id: str = Field(min_length=1)
    watched: bool
