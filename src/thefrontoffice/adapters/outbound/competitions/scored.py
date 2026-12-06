"""What players have scored since a round, alike in every competition that scores in points (`OutcomeProvider`).

Each competition hands over each player's points by the round he played them
in, in its own scoring; this sums those from the round on and says it the
same way everywhere.
"""

from collections.abc import Mapping, Sequence

from thefrontoffice.domain.models import Stat


def since(
    played: Mapping[str, Sequence[tuple[int, float]]], week: int, unit: str, *, measure: str = "pts"
) -> dict[str, Stat]:
    """Each player's points from `week` on, and in how many of `unit` (singular): '38.4 pts in 3 games'.

    `measure` names what the points are: 'pts' of fantasy scoring, or a category league's 'value'.
    A player who has played nothing since is left out, rather than shown at nought: nought is a score.
    """
    found = {}
    for player_id, games in played.items():
        counted = [points for round_, points in games if round_ >= week]
        if counted:
            found[player_id] = Stat(
                label="Since",
                value=f"{sum(counted):.1f} {measure} in {len(counted)} {unit}{'' if len(counted) == 1 else 's'}",
            )
    return found
