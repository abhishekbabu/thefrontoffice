"""Adds for the fantasy playoffs: free agents whose club plays more or softer games in the playoff weeks ahead.

A basketball playoff week is won on games played, so in the week before the
playoffs and during them a free agent is worth an add where his run over the
playoff weeks left (`PlayoffRun`, `nba/playoffs.py`) beats the run of the
player he would replace (`competitions.playoffs.outplays`) and his value a game
times that run beats the drop's by `actions.MARGIN`. A schedule alone never
makes one: nobody ruled out, missing games, slumping, on a hot run his minutes
do not back, in trade talk (his own news), short of a rotation player's minutes,
or with his role falling is offered. Each is a streamer, spent out of the adds
the week's own moves leave, and never lets go an untouchable or anyone the list
already moves (`actions.droppable`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions.nba import views
from thefrontoffice.adapters.outbound.competitions.nba.actions import (
    OPEN,
    acquire,
    beats,
    droppable,
    held,
)
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import ruled_out
from thefrontoffice.adapters.outbound.competitions.nba.worth import HOT_MINUTES, Reading, falling, game_value
from thefrontoffice.adapters.outbound.competitions.playoffs import outplays
from thefrontoffice.domain.models import Action, PlayoffRun

LEAD = 1
"""How many weeks before the playoffs start their adds are offered: the week before, when the runs ahead are the
next ones played. Earlier, an add spent on a schedule weeks away is one the regular season loses."""

ADDS = 2
"""Playoff adds at once, and never more than the adds the week's own moves leave."""


@dataclass(frozen=True)
class Season:
    """Where the league's fantasy playoffs stand: the week they start, and the week being played."""

    start: int
    week: int

    @property
    def near(self) -> bool:
        """Whether the playoffs are next week or under way (`LEAD`)."""
        return bool(self.start) and self.week >= self.start - LEAD

    @property
    def under_way(self) -> bool:
        return bool(self.start) and self.week >= self.start


def to_do(
    roster: Sequence[Player],
    wire: Sequence[Reading],
    readings: Mapping[str, Reading],
    runs: Mapping[str, PlayoffRun],
    room: int,
    keep: set[str],
    by_points: bool,
    season: Season,
    open_spots: int = 0,
) -> list[Action]:
    """The free agents most worth an add for the playoff weeks left, each over the weakest drop his run and his
    value a game beat, at most `ADDS` and `room`; none before the playoffs are near (`Season.near`).

    `keep` are the players the list already moves or the manager marked untouchable: none is picked up or let go.
    An open roster spot (`open_spots`) is taken before anyone is dropped.
    """
    if not season.near or room <= 0 or not runs:
        return []
    picks = sorted(
        (r for r in wire if r.player.player_key not in keep and _ready(r) and r.player.player_key in runs),
        key=lambda r: -_worth(r, runs),
    )
    drops: list[Reading | None] = [None] * open_spots
    drops += droppable(roster, readings, keep)
    items: list[Action] = []
    for pickup in picks:
        if len(items) >= min(room, ADDS):
            break
        at = next((i for i, d in enumerate(drops) if _beats(pickup, d, runs)), None)
        if at is not None:
            items.append(_item(pickup, drops.pop(at), runs, by_points, season))
    return items


def _ready(reading: Reading) -> bool:
    """Whether his news and role back an add: playing, healthy, holding his minutes, and out of trade talk."""
    if ruled_out(reading.player.status) or reading.missed or reading.talk or reading.cold or reading.unproven:
        return False
    if falling(reading.role):
        return False
    return reading.per_game is not None and (reading.minutes is None or reading.minutes >= HOT_MINUTES)


def _worth(reading: Reading, runs: Mapping[str, PlayoffRun]) -> float:
    """His value a game times his run against a usual one: what he is worth over the playoff weeks left."""
    found = runs.get(reading.player.player_key)
    return (game_value(reading) or 0.0) * (found.strength if found else 1.0)


def _beats(pickup: Reading, drop: Reading | None, runs: Mapping[str, PlayoffRun]) -> bool:
    """Whether `pickup` is worth `drop`'s spot over the playoff weeks: his run beats the drop's on schedule, and his
    worth over them beats the drop's by `MARGIN`. An open spot is his for any run with games."""
    mine = runs[pickup.player.player_key]
    if drop is None:
        return outplays(mine, None) and _worth(pickup, runs) > 0
    theirs = runs.get(drop.player.player_key)
    return theirs is not None and outplays(mine, theirs) and beats(_worth(pickup, runs), _worth(drop, runs))


def _item(
    pickup: Reading, drop: Reading | None, runs: Mapping[str, PlayoffRun], by_points: bool, season: Season
) -> Action:
    """'Pick up Duren (C, DET, 11 playoff games), drop Ware' as a streamer for the playoff weeks."""
    mine = runs[pickup.player.player_key]
    against = runs.get(drop.player.player_key) if drop is not None else None
    versus = f" vs {drop.player.name}'s {against.summary}" if drop is not None and against is not None else ""
    title = acquire(pickup.player, None, f"{mine.games} playoff games")
    weeks = " · ".join(f"{p.label} {p.games}" for p in mine.periods)
    return Action(
        kind="waiver",
        urgency="soon" if season.under_way else "later",
        title=f"{title}, drop {drop.player.name}" if drop is not None else title,
        reason=(
            f"Streamer for the playoffs: {mine.summary}{versus} ({weeks}). "
            f"{game_value(pickup) or 0.0:.1f} {'fpts' if by_points else 'value'} a game, role holding, no news against."
        ),
        player_id=pickup.player.player_key,
        drop=drop.player.player_key if drop is not None else "",
        pickup="streamer",
        players=views.compared(
            [
                ("in", held(pickup.player), pickup),
                *([("out", held(drop.player), drop)] if drop is not None else []),
            ],
            by_points,
        ),
        key=f"playoff-stream:{pickup.player.player_key}:{drop.player.player_key if drop is not None else OPEN}",
    )
