"""The best fifteen a Free Hit can field in one gameweek: picked whole, from everyone, inside the squad's money.

A Free Hit undoes itself after the gameweek, so its squad answers that week alone: the best eleven the
week's worth can buy, with the cheapest legal bench behind it. FPL's squad rules hold — two keepers, five
defenders, five midfielders, three forwards, never a fourth from one club — and the money is the squad's
selling value plus the bank, the squad's own players counted at what they sell for.

No solver: for each legal formation the eleven is filled best-first by the week's worth over the
cheapest bench, then, while it overspends, the starter whose downgrade loses least per £0.1m saved is
downgraded, and while money is left the upgrade gaining most is made. Only the `POOL` best and the
`CHEAP` cheapest of each position are weighed: past them nobody is a starter or a bench filler.
"""

from collections.abc import Iterable, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions.premier_league.rules import (
    MAX_PER_CLUB,
    Value,
    best_lineup,
    formations,
    plays,
)
from thefrontoffice.adapters.outbound.platforms.fpl.types import Player

SQUAD_SHAPE = {"GKP": 2, "DEF": 5, "MID": 5, "FWD": 3}
"""The fifteen every squad holds, by position: a rule of the game."""

POOL = 20
"""Players weighed per position for the eleven, best that week first: more than any eleven starts."""

CHEAP = 4
"""Players weighed per position for the bench, cheapest first: more than any bench holds of one position."""

UPGRADES = 15
"""Upgrades tried once the fifteen fits the money: one a place, and the eleven only has eleven."""


def best_fifteen(
    squad: Sequence[Player], market: Iterable[Player], bank: int, value: Value, selling: Mapping[int, int]
) -> list[Player]:
    """The fifteen a Free Hit fields this gameweek by `value`: the formation whose eleven expects most, inside
    the squad's selling value and `bank`; the squad itself where nothing better fits."""

    def price(p: Player) -> int:
        return selling.get(p.id, p.cost) if p.id in owned else p.cost

    owned = {p.id for p in squad}
    money = sum(price(p) for p in squad) + bank
    pool = _pool([*squad, *(p for p in market if p.id not in owned and plays(p))], value, price)
    best, most = list(squad), best_lineup(list(squad), value).points
    for shape in formations():
        found = _fifteen(shape, pool, money, value, price)
        if found is not None and (points := best_lineup(found, value).points) > most:
            best, most = found, points
    return best


def _pool(players: Iterable[Player], value: Value, price: Value) -> dict[str, list[Player]]:
    """Each position's `POOL` best by `value` and `CHEAP` cheapest, best first."""
    by_position: dict[str, list[Player]] = {}
    for p in players:
        by_position.setdefault(p.position, []).append(p)
    pool = {}
    for position, found in by_position.items():
        ranked = sorted(found, key=lambda p: (-value(p), p.id))
        cheapest = sorted(found, key=lambda p: (price(p), -value(p), p.id))[:CHEAP]
        chosen = {p.id: p for p in [*ranked[:POOL], *cheapest]}
        pool[position] = sorted(chosen.values(), key=lambda p: (-value(p), p.id))
    return pool


def _fifteen(
    shape: Mapping[str, int], pool: Mapping[str, list[Player]], money: int, value: Value, price: Value
) -> list[Player] | None:
    """The fifteen for one formation inside `money`; None where none fits it."""
    taken: set[int] = set()
    clubs: dict[str, int] = {}

    def take(p: Player) -> None:
        taken.add(p.id)
        clubs[p.team] = clubs.get(p.team, 0) + 1

    def fill(need: int, order: Sequence[Player]) -> list[Player] | None:
        chosen = []
        for p in order:
            if len(chosen) == need:
                break
            if p.id not in taken and clubs.get(p.team, 0) < MAX_PER_CLUB:
                take(p)
                chosen.append(p)
        return chosen if len(chosen) == need else None

    bench: list[Player] = []
    for position, size in SQUAD_SHAPE.items():
        cheapest = sorted(pool.get(position, []), key=lambda p: (price(p), -value(p), p.id))
        if (found := fill(size - shape.get(position, 0), cheapest)) is None:
            return None
        bench += found
    eleven: list[Player] = []
    for position in SQUAD_SHAPE:
        if (found := fill(shape.get(position, 0), pool.get(position, []))) is None:
            return None
        eleven += found

    def swaps(budget: float) -> Iterable[tuple[int, Player]]:
        """Each starter's replacement by somebody not taken, at his position, inside the clubs' limit."""
        for i, s in enumerate(eleven):
            for p in pool.get(s.position, []):
                fits = p.team == s.team or clubs.get(p.team, 0) < MAX_PER_CLUB
                if p.id not in taken and fits and price(p) - price(s) <= budget:
                    yield i, p

    def swap(i: int, p: Player) -> None:
        out = eleven[i]
        taken.discard(out.id)
        clubs[out.team] -= 1
        take(p)
        eleven[i] = p

    def spent() -> float:
        return sum(price(p) for p in [*eleven, *bench])

    def lost(s: tuple[int, Player]) -> tuple[float, int]:
        """What a downgrade loses per £0.1m it saves."""
        out, incoming = eleven[s[0]], s[1]
        return (value(out) - value(incoming)) / (price(out) - price(incoming)), incoming.id

    while spent() > money:
        cheaper = [(i, p) for i, p in swaps(-1) if price(eleven[i]) > price(p)]
        if not cheaper:
            return None
        swap(*min(cheaper, key=lost))
    for _ in range(UPGRADES):
        better = [(i, p) for i, p in swaps(money - spent()) if value(p) > value(eleven[i])]
        if not better:
            break
        i, p = max(better, key=lambda s: (value(s[1]) - value(eleven[s[0]]), -s[1].id))
        swap(i, p)
    return [*eleven, *bench]
