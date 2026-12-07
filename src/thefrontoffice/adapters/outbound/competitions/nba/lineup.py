"""The rest of a basketball week as daily lineups read it: which nights a player would actually start.

Yahoo sets a basketball lineup day by day, and each slot takes only some
positions (`rules.fits`). A player's game counts only on a night the lineup
has a slot he can fill once everyone else playing that night is placed — the
most of them any arrangement seats, a maximum matching of players to slots.
So a pickup is worth the nights he fills a slot that would otherwise sit
empty, and a drop costs the nights the lineup cannot seat somebody in his
place. A player ruled out counts from the day ESPN expects him back, a claim
from the day he clears waivers (`strength.nights`); nobody in an
injured slot plays.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.nba.model import UNSTARTED_SLOTS, Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import INJURED_SLOTS, fits
from thefrontoffice.adapters.outbound.competitions.nba.strength import nights
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame


@dataclass(frozen=True)
class Week:
    """The games still to tip off this week, the lineup's slots, and today."""

    games: Sequence[ScheduledGame]
    slots: tuple[str, ...]
    """Every slot that scores, once per place: ('PG', 'SG', 'G', ..., 'Util', 'Util')."""
    today: date
    end: date

    def quiet(self, before: date) -> list[date]:
        """The days after today and before `before`, inside the week, on which no club plays: a free add."""
        played = {day for g in self.games if (day := parse_day(g.date)) is not None}
        days = [self.today + timedelta(days=n) for n in range(1, (self.end - self.today).days + 1)]
        return [day for day in days if day < before and day not in played]


def slots(positions: Mapping[str, int]) -> tuple[str, ...]:
    """The lineup's scoring slots, one per place, from the settings' counts: bench and injured slots left out."""
    return tuple(slot for slot, count in positions.items() if slot not in UNSTARTED_SLOTS for _ in range(count))


def seated(players: Sequence[Player], lineup: Sequence[str]) -> int:
    """The most of `players` one lineup of `lineup`'s slots can start at once: a maximum matching."""
    return placed([p.position for p in players], lineup)


def placed(eligibilities: Sequence[str], lineup: Sequence[str]) -> int:
    """The most players eligible at `eligibilities` ('PG,SG' each) one lineup of `lineup`'s slots can start at once:
    a maximum matching, each slot taking whoever `rules.fits` lets it."""
    # How many a lineup seats does not hang on who is offered first, so the same players in any order are one count.
    return _placed(tuple(sorted(eligibilities)), tuple(lineup))


@lru_cache(maxsize=16_384)
def _placed(eligibilities: tuple[str, ...], lineup: tuple[str, ...]) -> int:
    """`placed`, kept: a streaming search asks it of the same night's players once per player on the wire."""
    return len(_seat(eligibilities, lineup, range(len(eligibilities))))


def best(eligibilities: Sequence[str], values: Sequence[float], lineup: Sequence[str]) -> set[int]:
    """Which of the players eligible at `eligibilities` the best lineup of `lineup`'s slots starts, by index: as many
    as `placed` seats, and of those the most `values` — what each adds started — in all.

    The same matching as `placed`, offered players the most valuable first: the sets of players
    one lineup can seat form a matroid, so taking each in that order whenever he still fits is exact.
    Ties go to the earlier index, so a caller lists the players it would rather keep first.
    """
    order = sorted(range(len(eligibilities)), key=lambda i: (-values[i], i))
    return _seat(eligibilities, lineup, order)


def chosen(players: Sequence[Player], lineup: Sequence[str]) -> list[Player]:
    """The players of `players`, offered in their order (best first), the lineup starts: each kept where it seats
    him beside those before — `best`'s matching, in the caller's order and keeping it."""
    kept = _seat([p.position for p in players], lineup, range(len(players)))
    return [player for index, player in enumerate(players) if index in kept]


def by_night(players: Iterable[Player], days: Mapping[str, Sequence[date]]) -> dict[date, list[Player]]:
    """Each night, the players of `players` who play it, from `days`, each one's nights by Yahoo key."""
    found: dict[date, list[Player]] = {}
    for player in players:
        for night in days.get(player.player_key, []):
            found.setdefault(night, []).append(player)
    return found


def slot_count(roster: Sequence[Player]) -> int:
    """How many a lineup starts as `roster` is set today: its active slots filled, or every active player where it
    sets none — the stand-in where the league lists no slots."""
    active = [p for p in roster if p.slot not in INJURED_SLOTS]
    return sum(1 for p in active if p.slot and p.slot != "BN") or len(active)


def started(
    order: Sequence[str],
    days: Mapping[str, frozenset[date]],
    slots: int,
    *,
    weekly: bool = False,
    lineup: Sequence[str] = (),
    positions: Mapping[str, str] | None = None,
) -> dict[str, int]:
    """How many games each player starts in a week, by key: each night, those of `order` who play that the
    lineup seats best first — as `forecast.starts` and the planner seat a night (`chosen`).

    `order` is the roster best first; `days` the nights each can play. With the league's scoring slots
    (`lineup`) and each player's eligibility by key (`positions`), a player starts where the slots still seat
    him beside those before, so a third centre on a night with one C slot and the Util taken sits however good
    he is; without them, the first `slots` who play. Where lineups are set for the week, those the lineup seats
    of everyone who plays at all that week play every game they have. No slots at all starts everybody who
    plays.
    """
    positioned = positions is not None and bool(lineup) and bool(slots)

    def seat(playing: Sequence[str]) -> Sequence[str]:
        if positioned and positions is not None:
            kept = _seat([positions.get(key, "") for key in playing], lineup, range(len(playing)))
            return [key for index, key in enumerate(playing) if index in kept]
        return playing[:slots] if slots else playing

    if weekly:
        return {key: n for key in seat([key for key in order if days.get(key)]) if (n := len(days[key]))}
    nightly: dict[date, list[str]] = {}
    for key in order:
        for night in days.get(key, ()):
            nightly.setdefault(night, []).append(key)
    counts: dict[str, int] = {}
    for playing in nightly.values():
        for key in seat(playing):
            counts[key] = counts.get(key, 0) + 1
    return {key: counts[key] for key in order if key in counts}


def _seat(eligibilities: Sequence[str], lineup: Sequence[str], order: Iterable[int]) -> set[int]:
    """The players of `order`, by index, a lineup seats when each is offered in turn and kept wherever he still fits:
    an augmenting path moves those already seated to free a slot he can take, and never unseats one."""
    held: dict[int, int] = {}

    def place(index: int, tried: set[int]) -> bool:
        for slot, name in enumerate(lineup):
            if slot in tried or not fits(name, eligibilities[index]):
                continue
            tried.add(slot)
            if slot not in held or place(held[slot], tried):
                held[slot] = index
                return True
        return False

    for index in order:
        place(index, set())
    return set(held.values())


Backs = Mapping[str, date | None]
"""The day ESPN expects each player back, by Yahoo key, where it reports him hurt."""


def _playing(roster: Sequence[Player], week: Week, backs: Backs) -> dict[date, list[Player]]:
    """Each night of the week, the active players of `roster` who can play it."""
    by_night: dict[date, list[Player]] = {}
    for player in roster:
        if player.slot in INJURED_SLOTS:
            continue
        for night in nights(player, week.games, backs.get(player.player_key)):
            by_night.setdefault(night, []).append(player)
    return by_night


def nightly(roster: Sequence[Player], week: Week, backs: Backs) -> dict[date, int]:
    """The games `roster`'s lineup can start each night of `week`'s games: its players who can play that night
    (`_playing`), as many as its slots seat (`seated`). A night none of them plays is not in it."""
    return {night: seated(playing, week.slots) for night, playing in _playing(roster, week, backs).items()}


def open_positions(
    roster: Sequence[Player], week: Week, backs: Backs, positions: Sequence[str]
) -> dict[date, list[str]]:
    """Each night of `week`'s games from today, which of `positions` a pickup could start at: those whose player
    would let the lineup seat one more beside everyone of `roster` playing that night (`placed`), as `nightly`
    seats them. A Util slot open takes any position; a G slot, a guard."""
    by_night = _playing(roster, week, backs)
    found: dict[date, list[str]] = {}
    for night in sorted({day for g in week.games if (day := parse_day(g.date)) is not None and day >= week.today}):
        held = [p.position for p in by_night.get(night, [])]
        now = placed(held, week.slots)
        found[night] = [position for position in positions if placed([*held, position], week.slots) > now]
    return found


def starts(roster: Sequence[Player], week: Week, backs: Backs) -> int:
    """The games `roster`'s daily lineups can start over the rest of the week."""
    return sum(nightly(roster, week, backs).values())


def open_nights(player: Player, roster: Sequence[Player], week: Week, backs: Backs) -> list[date]:
    """The nights `player`, added to `roster`, would start: he plays, and the lineup seats one more with him."""
    by_night = _playing(roster, week, backs)
    return [
        night
        for night in nights(player, week.games, backs.get(player.player_key))
        if seated([*by_night.get(night, []), player], week.slots) > seated(by_night.get(night, []), week.slots)
    ]


def streamed(roster: Sequence[Player], wire: Sequence[Player], week: Week, backs: Backs, adds: int) -> int:
    """The starts `adds` pickups from `wire` could add to `roster`'s week: each in turn the one who fills the most
    nights its lineup leaves a slot open (`open_nights`), joining it before the next.

    What a side that streams can still make up: it drops a player who would
    not have started, so nobody's games are lost to the add.
    """
    held, pool, extra = list(roster), list(wire), 0
    for _ in range(max(0, adds)):
        found = max(((len(open_nights(p, held, week, backs)), p) for p in pool), key=lambda f: f[0], default=None)
        if found is None or not found[0]:
            break
        extra += found[0]
        held.append(found[1])
        pool.remove(found[1])
    return extra


def needed_nights(player: Player, roster: Sequence[Player], week: Week, backs: Backs) -> list[date]:
    """The nights `roster` would start one fewer without `player`: what dropping him costs."""
    others = [p for p in roster if p.player_key != player.player_key]
    return open_nights(player, others, week, backs) if player.slot not in INJURED_SLOTS else []
