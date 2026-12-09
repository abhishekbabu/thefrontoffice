"""A head-to-head playoff bracket in weeks: how many rounds, how long each, what each is called, and who plays whom.

Every head-to-head league runs the same single-elimination bracket from its
playoff start week; the platforms differ only in how they say how long a round
lasts, which each competition reads into `lengths` itself.

A platform whose weekly pairings do not follow the bracket — Sleeper keeps the
regular season's schedule in its matchups for the playoff weeks — is paired
from the bracket itself (`spot`): who plays whom, who has a bye, who waits on
another match, and who is out.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from thefrontoffice.domain.models import BracketStanding

ROUND_NAMES = ("Final", "Semifinals", "Quarterfinals")
"""The bracket's last rounds, counted back from the final; any earlier is "Round N"."""


def lengths(teams: int, *, two_week_rounds: bool = False, two_week_final: bool = False) -> list[int]:
    """Each round's length in weeks, first round first; empty for a bracket of no teams.

    `teams` take ceil(log2(teams)) rounds — byes fill the first where it is not a
    power of two — each one week, or two for every round or for the final alone.
    """
    if teams < 2:
        return []
    rounds = [2 if two_week_rounds else 1] * math.ceil(math.log2(teams))
    if two_week_final:
        rounds[-1] = 2
    return rounds


def byes(teams: int) -> int:
    """The seeds a bracket of `teams` sends straight to its second round: those a power of two leaves over, the
    top ones; none for a bracket of a power of two, or of fewer than three."""
    if teams < 3:
        return 0
    return 2 ** math.ceil(math.log2(teams)) - teams


def round_at(rounds: list[int], start: int, week: int) -> tuple[int, int] | None:
    """Which round `week` falls in, counted from 1, and which of that round's weeks it is; None outside the bracket."""
    if week < start:
        return None
    first = start
    for number, length in enumerate(rounds, start=1):
        if week < first + length:
            return number, week - first + 1
        first += length
    return None  # past the final: no week the league plays


def round_name(rounds: list[int], start: int, week: int) -> str:
    """Which round `week` falls in — "Semifinals", "Final, week 1 of 2" — or empty outside the bracket."""
    at = round_at(rounds, start, week)
    if at is None:
        return ""
    number, nth = at
    from_end = len(rounds) - number
    name = ROUND_NAMES[from_end] if from_end < len(ROUND_NAMES) else f"Round {number}"
    length = rounds[number - 1]
    return f"{name}, week {nth} of {length}" if length > 1 else name


# ── who plays whom ──────────────────────────────────────────────────────


class Feed(Protocol):
    """Where an unsettled side of a match comes from: the winner, or the loser, of an earlier match."""

    @property
    def won(self) -> bool: ...
    @property
    def match(self) -> int: ...


class Match(Protocol):
    """One match of a bracket as the platform publishes it: its sides, settled or still to be fed, and its result."""

    @property
    def match(self) -> int:
        """Unique within its bracket."""
        ...

    @property
    def round(self) -> int:
        """Counted from 1."""
        ...

    @property
    def first(self) -> int | None:
        """The team on one side, where settled."""
        ...

    @property
    def second(self) -> int | None: ...
    @property
    def first_from(self) -> Feed | None:
        """Where `first` comes from while it is unsettled; None for a side seeded into the match."""
        ...

    @property
    def second_from(self) -> Feed | None: ...
    @property
    def winner(self) -> int | None:
        """Whoever won it, once played."""
        ...

    @property
    def loser(self) -> int | None: ...
    @property
    def place(self) -> int | None:
        """The finishing place it decides — 1 for the final, 3 for third — or None for a round on the way."""
        ...


class Bracket(Protocol):
    """The league's playoffs: the championship bracket, and the consolation one beside it."""

    @property
    def winners(self) -> Sequence[Match]: ...
    @property
    def losers(self) -> Sequence[Match]: ...


@dataclass(frozen=True)
class Spot:
    """One team's place in one round of the bracket."""

    standing: BracketStanding
    match: int | None = None
    """The match, numbered apart across the two brackets (`CONSOLATION_IDS`); None outside one."""
    opponent: int | None = None
    """Who it plays, once settled."""
    candidates: tuple[int, ...] = ()
    """Awaiting: the settled sides of the match whose winner, or loser, it plays."""
    feed_won: bool = True
    """Awaiting: whether it plays that match's winner rather than its loser."""
    consolation: bool = False
    """Whether the match is in the consolation bracket rather than the championship's."""
    place: int | None = None
    """The finishing place the match decides, where it decides one."""


CONSOLATION_IDS = 1000
"""Added to a consolation match's number so it never shares a pairing with a championship match."""


def spot(bracket: Bracket, team: int, round_number: int) -> Spot:
    """Where `team` stands in round `round_number`, the championship bracket read first."""
    for matches, consolation in ((bracket.winners, False), (bracket.losers, True)):
        found = _placed(matches, team, round_number, consolation)
        if found is not None:
            return found
    for matches in (bracket.winners, bracket.losers):
        if any(_could_land(matches, m, team) for m in matches if m.round == round_number):
            return Spot("pending")
    if any(team in _sides(bracket.winners, m) for m in bracket.winners if m.round > round_number):
        return Spot("bye")
    return Spot("out")


def _placed(matches: Sequence[Match], team: int, round_number: int, consolation: bool) -> Spot | None:
    """The match `team` is settled into this round, and whom against; None where it is in none."""
    for m in matches:
        sides = _sides(matches, m)
        if m.round != round_number or team not in sides:
            continue
        other, feed = (sides[1], m.second_from) if sides[0] == team else (sides[0], m.first_from)
        number = m.match + (CONSOLATION_IDS if consolation else 0)
        if other is not None:
            return Spot("playing", number, opponent=other, consolation=consolation, place=m.place)
        source = _numbered(matches, feed.match) if feed else None
        candidates = tuple(t for t in _sides(matches, source) if t is not None) if source else ()
        return Spot(
            "awaiting",
            number,
            candidates=candidates,
            feed_won=feed.won if feed else True,
            consolation=consolation,
            place=m.place,
        )
    return None


def _sides(matches: Sequence[Match], m: Match) -> tuple[int | None, int | None]:
    """Both sides of a match, each settled once the match feeding it has been played."""
    return _side(matches, m.first, m.first_from), _side(matches, m.second, m.second_from)


def _side(matches: Sequence[Match], team: int | None, feed: Feed | None) -> int | None:
    if team is not None or feed is None:
        return team
    source = _numbered(matches, feed.match)
    if source is None:
        return None
    return source.winner if feed.won else source.loser


def _could_land(matches: Sequence[Match], m: Match, team: int) -> bool:
    """Whether `team` may yet fill an unsettled side of `m`, by how a match it is still in goes."""
    for settled, feed in ((m.first, m.first_from), (m.second, m.second_from)):
        if feed is None or _side(matches, settled, feed) is not None:
            continue
        source = _numbered(matches, feed.match)
        if source is not None and (team in _sides(matches, source) or _could_land(matches, source, team)):
            return True
    return False


def _numbered(matches: Sequence[Match], number: int) -> Match | None:
    return next((m for m in matches if m.match == number), None)
