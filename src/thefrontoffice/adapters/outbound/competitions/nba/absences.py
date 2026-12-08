"""A basketball day played without the players you rostered who were out hurt, against it had they played.

Who was out hurt is read off the day itself: his club had a game, he has no
figure and no minutes in it, and he sat in an injured slot, carried a status
kept for the day saying he was hurt, or ESPN reported an injury over it that
was no rest. A rest night or a healthy scratch is no injury, and costs nothing here.

The day had he played sets each of them, at his usual game, beside your
starters at what they did, and seats the best of them (`lineup.best`), so he
takes the slot of whoever did least in it — or one left empty — and nobody
else's. What that adds is counted as the lineups are (`bench.period`): in
fantasy points, or in the categories' worth where weeks are won on categories,
and the swaps re-score the week (`day.rescored`).
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date

from thefrontoffice.adapters.outbound.competitions.bench import Placed, period
from thefrontoffice.adapters.outbound.competitions.nba.day import INJURED, AgainstBest, Counted, Hurt, played
from thefrontoffice.adapters.outbound.competitions.nba.lineup import best
from thefrontoffice.adapters.outbound.competitions.nba.model import INJURED_SLOTS, UNSTARTED_SLOTS, Player
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame

Value = Callable[[Counted], float]
"""What one game of a printed line adds started: its fantasy points, or its worth across the categories."""


def out_hurt(
    roster: Sequence[Player],
    games: Sequence[ScheduledGame],
    statuses: Mapping[str, str],
    injuries: Mapping[str, Sequence[Hurt]],
    on: date,
    minutes: Mapping[str, float],
) -> set[str]:
    """Who of `roster` was out hurt for a game his club played on `on`, by Yahoo's key.

    `games` are the day's; `statuses` each player's status kept for the day; `injuries` every injury ESPN reported
    of him this season; `minutes` what the box scores give him that day.
    """

    def hurt(player: Player) -> bool:
        if not any(g.opponent_of(player.team.upper()) is not None for g in games):
            return False
        if played(player) or minutes.get(player.player_key, 0.0) > 0:
            return False
        reported = any(h.covers(on) and not h.rest for h in injuries.get(player.player_key, ()))
        return player.slot in INJURED_SLOTS or statuses.get(player.player_key, "").upper() in INJURED or reported

    return {p.player_key for p in roster if hurt(p)}


def healthy(
    week: int,
    on: date,
    roster: Sequence[Player],
    out: Mapping[str, Counted],
    slots: Sequence[str],
    value: Value,
    minutes: Mapping[str, float],
) -> AgainstBest:
    """Your lineup on a day played against it had nobody been out hurt: each of `out`, by Yahoo's key his usual
    game, offered at it beside your starters at what they did, the best of them seated.

    A starter out hurt scored nothing and is offered at his usual game; one who
    did not take the floor otherwise counts nought, so a slot nobody played in
    is the first one taken. The swaps carry the usual game in, and the day's
    line of each starter it leaves out.
    """
    starters = [p for p in roster if p.slot not in UNSTARTED_SLOTS and p.player_key not in out]
    hurt = [p for p in roster if p.player_key in out]

    def did(player: Player) -> float:
        return value(player) if played(player) or minutes.get(player.player_key, 0.0) > 0 else 0.0

    pool = [*starters, *hurt]
    values = [*(did(p) for p in starters), *(value(out[p.player_key]) for p in hurt)]
    chosen = {pool[i].player_key for i in best([p.position for p in pool], values, slots)}
    placed = [
        Placed(player_id=p.player_key, name=p.name, value=v, started=p.player_key not in out)
        for p, v in zip(pool, values, strict=True)
    ]
    return AgainstBest(
        period=period(week, placed, chosen, day=on),
        added=tuple(out[p.player_key] for p in hurt if p.player_key in chosen),
        dropped=tuple(p for p in starters if p.player_key not in chosen),
    )
