"""Which free agent to hold now for the fantasy playoffs, alike in every competition.

A playoff stash is a player worth more in the weeks that decide the title than
in the weeks before them: hurt now and back in time, behind a starter whose
work is about to be his, or on a role already growing, with a soft run of
playoff games. He is held in a bench spot, so he must beat in those weeks the
weakest player that spot holds now.

A projection alone never makes one: each competition names the signal that
does (`Stash.because`) — a return date, a role, a depth chart — and a player
with none is not one, however his figures read.
"""

from collections.abc import Sequence
from dataclasses import dataclass

CONCENTRATED = 1.25
"""How many times his worth now his playoff weeks must be before his value counts as theirs: a quarter more."""

BEATS_BY = 1.0
"""Points a playoff week he must beat the bench spot's weakest player by: about the noise in a week's projection."""


@dataclass(frozen=True)
class Stash:
    """One free agent read for the playoffs: his worth a week now and in the playoff weeks, and why."""

    player_id: str
    now: float
    """His worth a week as the to-do list reads it now; nought while he is out."""

    playoffs: float
    """His worth a playoff week: projected over those weeks, byes counting nought, times their softness."""

    because: str
    """What besides his projection says his value is later: 'back wk 13', 'next behind Hall', 'role rising'."""


def worth_holding(found: Stash, bar: float | None) -> bool:
    """Whether he is a playoff stash over the weakest bench player, who is worth `bar` a playoff week (None where
    the bench has nobody to drop): a reason beside his projection, most of his value in the playoffs, and more
    than the spot holds then."""
    if not found.because:
        return False
    if found.playoffs < found.now * CONCENTRATED:
        return False
    return bar is None or found.playoffs >= bar + BEATS_BY


def best(found: Sequence[Stash], bar: float | None) -> Stash | None:
    """The one worth most in the playoffs of those `worth_holding`; None where none is."""
    held = [s for s in found if worth_holding(s, bar)]
    return max(held, key=lambda s: s.playoffs, default=None)
