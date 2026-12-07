"""How each manager in a league plays, read off the season's moves: who deals, who streams, who holds — and,
where waivers go to blind bids, what a claim has taken to win."""

from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.activity import ActivityRow
from thefrontoffice.domain.models.league import TeamRef

ManagerStyle = Literal["dealer", "streamer", "holder"]
"""How a manager plays, against the rest of his league: trades often, adds often, or keeps his roster."""


class MoveLog(BaseModel):
    """The league's moves this season, each as the activity shows it: what a manager profile is counted from."""

    moves: list[ActivityRow] = Field(default_factory=list, description="Every completed move this season, any order.")
    weeks: int = Field(ge=1, description="The weeks of the season the moves span, the current one included.")
    teams: list[TeamRef] = Field(
        default_factory=list,
        description="Every team in the league, named as its moves name it, so a team that made none still has a "
        "profile; yours marked.",
    )


class TradePartner(BaseModel):
    """A team a manager has traded with, and how often."""

    team: str
    trades: int


class ManagerProfile(BaseModel):
    """One manager's season of moves, and the style it reads as."""

    team: str
    team_id: str = Field(
        default="", description="The team by the platform's identifier, which a table row or a drawer's owner joins on."
    )
    is_mine: bool = False
    trades: int = Field(description="Trades completed this season.")
    adds: int = Field(description="Players added off the wire — free-agent adds, waiver claims, transfers in.")
    adds_per_week: float
    days_between_adds: float | None = Field(
        description="The mean days between one add and his next; null with fewer than two dated adds."
    )
    style: ManagerStyle
    partners: list[TradePartner] = Field(
        default_factory=list, description="Whom he has traded with, most trades first."
    )


class PositionBids(BaseModel):
    """The winning blind bids on players of one position, and the bid that beats most of them."""

    position: str
    bids: int = Field(description="Winning bids on record at this position.")
    median: float
    top: int
    suggested: int = Field(
        description="The least whole bid above the league's `ManagerProfiles.beat_share` of past winning bids at this "
        "position, or across every position where it has too few of its own (`pooled`)."
    )
    beats: float = Field(description="The share of past winning bids the suggestion is above, 0 to 1.")
    pooled: bool = Field(
        default=False, description="Whether the suggestion is read from every position's bids, this one having too few."
    )


class ManagerProfiles(BaseModel):
    """Every manager's profile, and the league's own thresholds that sort them into a style."""

    profiles: list[ManagerProfile] = Field(default_factory=list, description="Every team, most trades first.")
    weeks: int = Field(description="The weeks the profiles are counted over.")
    dealer_trades: int = Field(
        description="The fewest trades that read as a dealer here: the league's top quarter by trades, and never one."
    )
    streamer_adds: float = Field(
        description="Adds a week a streamer is above: the league's median manager's. At or under it, a holder."
    )
    beat_share: float = Field(description="The share of past winning bids a suggested bid is set to beat.")
    bids: list[PositionBids] = Field(
        default_factory=list,
        description="By position, most bids first, where the league's waivers go to blind bids; empty where none do.",
    )
