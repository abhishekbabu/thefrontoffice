"""What each team in a league is short of, has to spare, and has coming back with no room for: what a trade fixes."""

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.contest import ContestFormat
from thefrontoffice.domain.models.players import PlayerRef


class TeamNeeds(BaseModel):
    """One team's needs, read against the rest of the league.

    Keyed on the scoring format, never the sport: in a categories league the
    margins are categories; in a points league they are the lineup's positions.
    """

    team_id: str
    team: str
    is_mine: bool = False
    format: ContestFormat
    weak: list[str] = Field(
        default_factory=list,
        description="The categories, or positions, it sits furthest below the league in, weakest first.",
    )
    spare: list[str] = Field(
        default_factory=list,
        description="Those it sits furthest above the league in, strongest first: what it can give up.",
    )
    fewer_wins: list[str] = Field(
        default_factory=list,
        description="The categories the league awards to whoever has less of them — turnovers — so a player helps by "
        "putting up less. Empty in a points league.",
    )
    crunch: list[PlayerRef] = Field(
        default_factory=list,
        description="Players due back soon from an injured slot with no open spot to return to; `detail` says when.",
    )
