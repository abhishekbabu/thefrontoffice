"""How a simulated score is read, the same way by every simulation: a result, and a point in a range."""

import math
from collections.abc import Sequence

from thefrontoffice.domain.models import Outcome, outcome

WORTH: dict[Outcome, float] = {"won": 1.0, "drawn": 0.5, "lost": 0.0}


def result(mine: float, theirs: float) -> float:
    """What a result adds to a record: a win, half for a tie, nothing for a loss."""
    return WORTH[outcome(mine, theirs)]


def quantile[T: float](ordered: Sequence[T], share: float) -> T:
    """The value `share` of the way up `ordered`, which must be sorted and not empty: the nearest rank — the least
    value at or above which `share` of them sit, `ordered[ceil(share * n) - 1]`, never interpolated.

    The one definition every engine reads, so a simulation's floor and a manager's bid guide mean the same thing
    by the 10th or the 50th of a list. Nearest rank because it is always a value the list holds (a bid somebody
    made, a score a simulation drew) and because "beats `share` of them" is then one more than it, exactly.
    """
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]
