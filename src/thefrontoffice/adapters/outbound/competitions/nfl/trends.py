"""Football's usage trends: snap share, target share and touches over a player's last three games, beside his season.

Read off the game lines the week's evidence already holds (`evidence.Appearance`): Sleeper's weekly stats carry
each player's offensive snaps and his club's, his targets, carries and catches. A target share is his targets over
every target his club threw that week, which no row states; the evidence sums it.
"""

from collections.abc import Sequence

from thefrontoffice.adapters.outbound.competitions import trends
from thefrontoffice.adapters.outbound.competitions.nfl.evidence import (
    REGULAR,
    ROLE_GAMES,
    SNAP_POSITIONS,
    TARGET_POSITIONS,
    Appearance,
)
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.domain.models import Holder, Opportunity, RoleDependence, UsageTrend, UsageTrends
from thefrontoffice.domain.models.trends import opportunity, trend

RECENT = f"last {ROLE_GAMES} games"
SEASON = "season"

RUN = 8
"""Games a row's sparkline draws: about half a season, so a jump shows against what came before it."""

SNAP_STEP = 0.10
"""The least change in snap share that is a role: a tenth of the offense."""

TARGET_STEP = 0.05
"""The least change in target share that is a role: one target in twenty, about one more a game."""

TOUCH_STEP = 3.0
"""The least change in carries and catches a game that is a role."""

SNAP_LEAST, TARGET_LEAST, TOUCH_LEAST = REGULAR, 0.12, 8.0
"""The least of each that is a role worth adding: a regular's snaps (`evidence.REGULAR`), one target in eight, eight
touches a game."""

FEWEST = 2
"""Games he must have played to be read at all: one game is a game script."""


def board(state: Week) -> UsageTrends:
    """Your roster's trends, and the biggest rising roles on the wire and the league's other rosters
    (`trends.board`), each rising one with the hurt teammate whose work he took, where there is one."""
    mine = set(state.roster.player_ids)

    def held(player_id: str) -> Holder:
        return "mine" if player_id in mine else "rival" if player_id in state.owned else "free"

    found = [
        row
        for player_id, games in state.evidence.appearances.items()
        if (row := read(state, player_id, games, held(player_id))) is not None
    ]

    def reasons(rows: Sequence[UsageTrend]) -> dict[str, RoleDependence]:
        found = {
            t.player_id: trends.boosted([s.dependence(state.injuries.expected) for s in state.teammates.splits(meta)])
            for t in rows
            if (meta := state.players.get(t.player_id)) is not None
        }
        return {pid: role for pid, role in found.items() if role is not None}

    return trends.board(found, recent=RECENT, season=SEASON, reasons=reasons, watchable=True)


def read(state: Week, player_id: str, games: Sequence[Appearance], held: Holder) -> UsageTrend | None:
    """His trend, where the catalog places him at a position snaps are counted for and he has played `FEWEST` games."""
    meta = state.players.get(player_id)
    if meta is None or meta.position not in SNAP_POSITIONS or len(games) < FEWEST:
        return None
    recent = games[-ROLE_GAMES:]
    return trend(
        player_id=player_id,
        name=meta.name,
        position=meta.position,
        team=meta.team,
        status=meta.injury_status,
        held=held,
        games=len(recent),
        measures=measures(games, meta.position),
        starts=[g.snap_share is not None and g.snap_share >= REGULAR for g in games],
        start_source="inferred",
    )


def measures(games: Sequence[Appearance], position: str) -> list[Opportunity]:
    """His snap share, target share where he is a receiver or a back, and touches: his last `ROLE_GAMES` of `games`
    (oldest first) beside all of them. A game whose club's snaps or targets went uncounted is left out of that share."""
    recent, run = games[-ROLE_GAMES:], games[-RUN:]
    found = []
    snaps = [g.snap_share for g in run if g.snap_share is not None]
    if snaps:
        found.append(
            opportunity(
                "Snap %",
                _mean([g.snap_share for g in recent]),
                _mean([g.snap_share for g in games]),
                step=SNAP_STEP,
                least=SNAP_LEAST,
                run=snaps,
                percent=True,
            )
        )
    if position in TARGET_POSITIONS:
        found.append(
            opportunity(
                "Tgt %",
                _mean([g.target_share for g in recent]),
                _mean([g.target_share for g in games]),
                step=TARGET_STEP,
                least=TARGET_LEAST,
                run=[g.target_share for g in run if g.target_share is not None],
                percent=True,
            )
        )
    found.append(
        opportunity(
            "Touches",
            trends.mean([g.touches for g in recent]),
            trends.mean([g.touches for g in games]),
            step=TOUCH_STEP,
            least=TOUCH_LEAST,
            run=[g.touches for g in run],
        )
    )
    return found


def _mean(shares: Sequence[float | None]) -> float:
    """The average of the shares that were counted."""
    return trends.mean([s for s in shares if s is not None])
