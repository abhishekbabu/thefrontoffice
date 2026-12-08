"""Which untouchables bind, and how a prompt tells the model about them: alike in every competition.

The choosers of drops, trades and transfers already leave them alone; the
model is told as well, so it argues the week without letting them go, and the
scouting engine drops any move of its that does regardless (`CompetitionContext.untouchable`).

A mark is kept for next season as much as this one: in a league whose rosters
start over, once its fantasy playoffs begin there is no next season to keep a
player for, and the only question is who scores the most in the weeks left.
The marks stay stored, but no longer bind a drop there (`binding`).
"""

from collections.abc import Collection

WAIVED = "untouchable, but it's the playoffs"
"""What a drop of a player whose mark no longer binds (`binding`) says of him."""


def binding(marks: frozenset[str], *, playoffs: bool, keeps: bool) -> frozenset[str]:
    """The `marks` a drop must leave alone: all of them, but none in the playoffs of a league that `keeps` nobody
    into next season."""
    return frozenset() if playoffs and not keeps else marks


def note(names: Collection[str]) -> list[str]:
    """The line naming who is untouchable; none where nobody is, so a prompt without one reads as it did."""
    if not names:
        return []
    return [
        f"Untouchable — the manager's to keep, whatever the figures; never suggest dropping, trading or selling: "
        f"{', '.join(sorted(names))}."
    ]


def given(names: Collection[str]) -> list[str]:
    """The line saying a proposed trade gives away untouchables; none where it gives none.

    The manager proposed it, so it is not refused: the model is told to say so
    plainly and weigh whether what comes back is worth breaking the mark.
    """
    if not names:
        return []
    return [
        f"This trade gives away players the manager marked untouchable: {', '.join(sorted(names))}. "
        "Say so plainly in the verdict, and weigh whether the return is worth breaking that."
    ]
