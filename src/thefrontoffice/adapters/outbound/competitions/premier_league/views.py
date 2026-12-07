"""How an FPL player reads on a page: a squad or market row. The drawer that opens on him is `drawer.py`.

Split from the provider because it is the one question asked of a player in
every view — your squad, anybody else's, the market, a player opened on his
own — and the provider is the place a gameweek is gathered, not drawn.

Everything here reads the bootstrap catalog every other call already reads,
so depth costs nothing.
"""

from collections.abc import Callable, Mapping

from thefrontoffice.adapters.outbound.competitions.premier_league.news import expected_return
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import (
    Roster,
    Value,
    plays,
)
from thefrontoffice.adapters.outbound.platforms.fpl.types import (
    Opponent,
    Player,
    as_millions,
)
from thefrontoffice.domain.models import (
    PLAYER_COLUMN,
    POSITION_COLUMN,
    SLOT_COLUMN,
    STATUS_COLUMN,
    PlayerCard,
    RoleDependence,
    Stat,
)


def squad_cards(
    squad: Roster, value: Value, roles: Callable[[Player], list[RoleDependence]] = lambda player: []
) -> list[PlayerCard]:
    """One table shape for any manager's fifteen, each at his worth for the gameweek to come (`value`), and whose
    absence his points hang on where `roles` reads it."""
    return [
        PlayerCard(
            player_id=str(player.id),
            club=player.team,
            ruled_out=not plays(player),
            lineup="starter" if pick.is_starting else "bench",
            expected_return=expected_return(player),
            dependence=next(iter(roles(player)), None),
            dependences=roles(player),
            columns={
                **_market_columns(player, value),
                SLOT_COLUMN: ("C" if pick.is_captain else "XI") if pick.is_starting else "BN",
            },
            values=_market_values(player, value),
        )
        for pick, player in squad.picked
    ]


def market_card(player: Player, value: Value, fixtures: Mapping[str, int] | None = None) -> PlayerCard:
    """One player on the market; `fixtures` is each club's matches in the gameweek to come, where they loaded."""
    return PlayerCard(
        player_id=str(player.id),
        club=player.team,
        ruled_out=not plays(player),
        expected_return=expected_return(player),
        this_week=gameweek(player, fixtures[player.team], value(player))
        if fixtures is not None and player.team in fixtures
        else None,
        columns=_market_columns(player, value),
        values=_market_values(player, value),
    )


def gameweek(player: Player, matches: int, worth: float) -> Stat:
    """His gameweek as a pick reads it: 'Blank' toned warning, '1 fixture', or 'Double' toned good; then FPL's xP and
    the app's own `worth` for the gameweek, the figure his Worth column, the eleven and every transfer read."""
    said = (
        "Blank"
        if matches == 0
        else "1 fixture"
        if matches == 1
        else "Double"
        if matches == 2
        else f"{matches} fixtures"
    )
    tone = "warning" if matches == 0 else "good" if matches > 1 else "neutral"
    return Stat(label=said, value=f"{player.expected_points:.1f} xP · {WORTH_COLUMN.lower()} {worth:.1f}", tone=tone)


WORTH_COLUMN = "Worth"
"""What he adds the gameweek to come (`worth.Worth.week`): what the market is sorted on."""


def _market_values(player: Player, value: Value) -> dict[str, float]:
    """The numbers behind the formatted columns, so any of them can be
    sorted on. "£15.5m" sorted as text sits below "£9.0m"."""
    return {
        "Price": player.cost / 10,
        WORTH_COLUMN: value(player),
        "xPts": player.expected_points,
        "Form": player.form,
        "Points": float(player.total_points),
        "xGI": player.expected_goal_involvements,
        "Owned": player.selected_by,
    }


def _market_columns(player: Player, value: Value) -> dict[str, str]:
    return {
        PLAYER_COLUMN: player.name,
        POSITION_COLUMN: player.position,
        "Club": player.team,
        "Price": as_millions(player.cost),
        WORTH_COLUMN: f"{value(player):.1f}",
        "xPts": f"{player.expected_points:.1f}",
        "Form": f"{player.form:.1f}",
        "Points": str(player.total_points),
        "xGI": f"{player.expected_goal_involvements:.2f}",
        "Owned": f"{player.selected_by:.1f}%",
        STATUS_COLUMN: player.availability,
    }


def fixture_text(opponents: list[Opponent], name_of: Callable[[str], str] = str) -> str:
    """A club's matches this gameweek as a row reads them: 'vs LIV (2), at MCI (4)'.

    `name_of` spells the opponent. A lineup row has room for three letters and
    a drawer has room for the club, so the caller decides.
    """
    if not opponents:
        return "no fixture"
    return ", ".join(f"{'vs' if m.home else 'at'} {name_of(m.club)} ({m.difficulty})" for m in opponents)
