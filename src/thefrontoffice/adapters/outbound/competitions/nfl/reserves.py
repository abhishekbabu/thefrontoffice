"""Which of your players could start each week: Sleeper keeps a roster's reserve and taxi slots as they are now.

A past week's lineup is judged against the best one from the players who could
have started it, and a player in an injured-reserve or taxi slot could not.
Sleeper publishes only today's slots, so each week the league is read, each of
your players' slot is kept as last read before his club kicked off (`record`):
that is the slot he locked in. A week read back takes a kept slot as fact.
A player on bye has no kickoff, so his is the last read that week.

For a player with no slot kept that week (`could_start`), the week's own facts
decide: a player you started was active; one who scored that week, and holds no
reserve or taxi slot now, played and so was not on reserve (injured reserve
takes only players ruled out). The rest are inferred: one on injured reserve now
was active the weeks he scored and reserved the weeks he did not; one on the taxi
squad now was on it then, since a promotion off it is for good; one who scored
nothing was on the bench, where it can only matter against a starter who scored
below nought.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Protocol

from thefrontoffice.adapters.outbound.competitions.nfl.model import PlayerInfo, Team


class ReserveLog(Protocol):
    """Each week's slots of your players, by league: kept on disk by `storage/reserves.py`."""

    def week(self, league_id: str, week: int) -> dict[str, bool] | None:
        """Whether each player was in a reserve or taxi slot, as last read before his game; None for a week not kept."""
        ...

    def keep(self, league_id: str, week: int, reserved: dict[str, bool]) -> None:
        """Keep the week's, replacing anything kept for it earlier."""
        ...


def record(
    log: ReserveLog,
    league_id: str,
    week: int,
    roster: Team,
    players: Mapping[str, PlayerInfo],
    started: Collection[str],
) -> None:
    """Keep the slot of each of your players whose club has yet to kick off: one already locked keeps the slot he
    was last read in before, and one first read after his kickoff has none kept."""
    kept = log.week(league_id, week) or {}
    held = set(roster.reserve_ids)
    fresh = {
        pid: pid in held for pid in roster.player_ids if (info := players.get(pid)) is None or info.team not in started
    }
    if any(kept.get(pid) != reserved for pid, reserved in fresh.items()):
        log.keep(league_id, week, kept | fresh)


@dataclass(frozen=True)
class Eligibility:
    """Who could start a week: each player read as fact, and those whose slot that week had to be inferred."""

    active: frozenset[str]
    """Could have started, on the week's own facts or a kept slot."""
    assumed: frozenset[str]
    """Inferred to have been active, with no slot kept and nothing in the week settling it."""
    doubted: frozenset[str]
    """Every player whose slot that week was inferred, whichever way: `assumed` and those inferred reserved."""


def could_start(
    points: Mapping[str, float], started: Collection[str], kept: Mapping[str, bool] | None, roster: Team
) -> Eligibility:
    """Who of the players holding `points` that week could have started it (see the module)."""
    kept = kept or {}
    reserve, injured = set(roster.reserve_ids), set(roster.ir_ids)
    active: set[str] = set()
    assumed: set[str] = set()
    doubted: set[str] = set()
    for pid, scored in points.items():
        if pid in started or (pid in kept and not kept[pid]):
            active.add(pid)
        elif pid in kept:
            continue
        elif scored and pid not in reserve:
            active.add(pid)
        else:
            doubted.add(pid)
            taxi = pid in reserve and pid not in injured
            if not taxi and (scored or pid not in injured):
                assumed.add(pid)
    return Eligibility(active=frozenset(active), assumed=frozenset(assumed), doubted=frozenset(doubted))
