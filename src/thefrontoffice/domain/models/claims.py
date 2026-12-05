"""When a claim on a player on waivers goes through, and the games of his it comes too late for."""

from datetime import date

from pydantic import BaseModel, Field, computed_field

from thefrontoffice.domain.models.values import Tone

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class ClaimWindow(BaseModel):
    """A player on waivers: claimed rather than added, so he is yours only once the claim clears.

    Only a player a claim must wait on has one. A free agent added at once has
    none, and nor does a game with no waivers at all.
    """

    player_id: str
    clears: date = Field(description="The day the claim goes through, on the league's clock: he can play from it.")
    missed: int = Field(
        default=0, description="His games before it clears: the ones a claim made now comes too late for."
    )

    @computed_field
    @property
    def plays_before(self) -> bool:
        """Whether he plays before the claim clears, so a claim misses at least one of his games."""
        return self.missed > 0

    @computed_field
    @property
    def label(self) -> str:
        """'Clears Wed 25 Nov', then '· misses 2 games' where it comes too late for some of his."""
        day = f"{_WEEKDAYS[self.clears.weekday()]} {self.clears.day} {_MONTHS[self.clears.month - 1]}"
        misses = f" · misses {self.missed} game{'s' if self.missed != 1 else ''}" if self.missed else ""
        return f"Clears {day}{misses}"

    @computed_field
    @property
    def tone(self) -> Tone:
        """'warning' where a claim misses some of his games; neutral where it clears in time for all of them."""
        return "warning" if self.missed else "neutral"
