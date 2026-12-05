"""A free agent to hold on the bench now for the fantasy playoff weeks (`competitions/stashes.py`).

Before the playoffs start, the wire's backs and receivers are read for the
weeks after the regular season: his projection over the playoff weeks, a bye
nought, times how soft his run of opponents is (`views.playoff_runs`) and his
usage. He is offered only with a reason besides that projection — back from
injury before the playoffs (ESPN's estimate), next on the depth chart behind a
hurt first back, or a role already rising (`roles.heading`) — and only over the
bench player the drop order names first (`actions.drop_candidate`), which never
names an untouchable, and takes a stash or a handcuff last.
"""

from collections.abc import Callable, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions import stashes
from thefrontoffice.adapters.outbound.competitions.nfl import views
from thefrontoffice.adapters.outbound.competitions.nfl.actions import Item, drop_candidate, drop_reason
from thefrontoffice.adapters.outbound.competitions.nfl.handcuffs import understudies
from thefrontoffice.adapters.outbound.competitions.nfl.injuries import return_week
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game, NFLSource, Projection, open_spots
from thefrontoffice.adapters.outbound.competitions.nfl.outlook import weeks_left
from thefrontoffice.adapters.outbound.competitions.nfl.roles import heading
from thefrontoffice.adapters.outbound.competitions.nfl.rules import playoff_round, ruled_out, season_end
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.nfl.worth import usage, worth
from thefrontoffice.adapters.outbound.competitions.teammates import surname
from thefrontoffice.domain.models import Action, PlayoffRun

STASHED_POSITIONS = frozenset({"RB", "WR", "TE"})
"""Who is stashed for a role: a quarterback, kicker or defense is streamed for the week, not held for it."""


def to_do(
    client: NFLSource,
    state: Week,
    schedule: Mapping[int, Sequence[Game]],
    signable: Callable[[str], bool],
    listed: Sequence[Item],
    started: set[str],
) -> list[Item]:
    """The one free agent most worth holding for the playoffs over the weakest bench spot; none before a league
    with playoffs is in sight, once they start, or where nobody is (`stashes.worth_holding`).

    `listed` is the rest of the to-do list: a player it moves or drops is never this one or his drop.
    """
    weeks = [w for w in range(state.week + 1, season_end(state.league) + 1) if playoff_round(state.league, w)]
    if not weeks or playoff_round(state.league, state.week):
        return []
    named = {pid for item in listed for pid in (item.action.player_id, item.action.replaces, item.action.drop) if pid}
    reasons = _reasons(state, schedule, signable, named, weeks[0])
    if not reasons:
        return []
    loaded = weeks_left(client, state)
    if not loaded:
        return []
    ahead: Mapping[int, Mapping[str, Projection]] = loaded
    bench = [p for p in state.bench if p.team not in started]
    dropped = {item.action.drop for item in listed if item.action.drop}
    room = open_spots(state.league, state.roster) - sum(1 for item in listed if item.is_pickup and not item.action.drop)
    drop = None if room > 0 else drop_candidate(state, bench, named | dropped)
    if room <= 0 and drop is None:
        return []
    ids = [*reasons, *([drop.player_id] if drop else [])]
    runs = views.playoff_runs(state, schedule, ids)

    def playoffs(pid: str) -> float:
        projected = sum(p.points for w in weeks if (p := ahead.get(w, {}).get(pid)))
        return projected / len(weeks) * _softness(runs.get(pid)) * usage(state, pid)

    found = [
        stashes.Stash(player_id=pid, now=_now(state, pid), playoffs=playoffs(pid), because=because)
        for pid, because in reasons.items()
    ]
    bar = playoffs(drop.player_id) if drop else None
    chosen = stashes.best(found, bar)
    if chosen is None:
        return []
    return [_item(state, chosen, drop, bar, weeks)]


def _reasons(
    state: Week, schedule: Mapping[int, Sequence[Game]], signable: Callable[[str], bool], named: set[str], first: int
) -> dict[str, str]:
    """Each free agent with a reason besides his projection to be worth more by the playoffs, and the reason."""
    free = [
        pid
        for pid, meta in state.players.items()
        if pid not in state.owned and pid not in named and meta.position in STASHED_POSITIONS and signable(pid)
    ]
    behind = understudies(state.players, free)
    found: dict[str, str] = {}
    for pid in free:
        if (back := state.injuries.returns(pid)) is not None:
            week = return_week(back, schedule)
            if week is not None and state.week < week < first:
                found[pid] = f"back wk {week}"
                continue
        ahead = behind.get(pid)
        if ahead is not None and ahead.injury_status:
            found[pid] = f"next behind {surname(ahead.name)} ({ahead.injury_status})"
            continue
        heading_now = heading(state, pid)
        if heading_now is not None and heading_now.direction == "rising":
            found[pid] = "role rising"
    return found


def _now(state: Week, pid: str) -> float:
    """His worth a week now; nought while he is ruled out or unprojected."""
    meta = state.players[pid]
    projection = state.projections.get(pid)
    if projection is None or ruled_out(meta.injury_status):
        return 0.0
    return worth(state, projection) or 0.0


def _softness(found: PlayoffRun | None) -> float:
    """How soft his playoff games are, a game: 1 even, ±10% at most; even where his run is unknown."""
    if found is None or not found.games:
        return 1.0
    return found.strength * len(found.periods) / found.games


def _item(state: Week, chosen: stashes.Stash, drop: Projection | None, bar: float | None, weeks: list[int]) -> Item:
    meta = state.players[chosen.player_id]
    span = f"wk {weeks[0]}" + (f"–{weeks[-1]}" if len(weeks) > 1 else "")
    against = f" vs {surname(drop.name)}'s {bar:.1f}" if drop and bar is not None else ""
    spot = f" {drop_reason(state, drop)}" if drop else " Takes the open spot."
    return Item(
        "playoffs",
        Action(
            kind="waiver",
            urgency="later",
            title=f"Stash {meta.name} for the playoffs" + (f", drop {drop.name}" if drop else ""),
            reason=f"{chosen.because[:1].upper()}{chosen.because[1:]}; {chosen.playoffs:.1f} a week in {span}"
            f"{against}, {chosen.now:.1f} now.{spot}",
            player_id=chosen.player_id,
            drop=drop.player_id if drop else "",
            key=f"playoff-stash:{chosen.player_id}",
        ),
    )
