"""The next few weeks of your roster: which of them byes and injuries leave short, and the pickup that fixes it.

A week where three starters are out at once is a loss that can be seen from a
month away, and a waiver claim made then costs a bench spot; made the morning
of, it costs whatever is left. So each coming week is projected as the roster
stands — Sleeper publishes projections weeks ahead, byes included — and one
that falls well below the roster's usual week says so, names who is missing,
and names the free agent who closes most of the gap.
"""

import logging
import statistics
from collections.abc import Callable, Collection, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions.nfl.actions import Item, drop_candidate, join
from thefrontoffice.adapters.outbound.competitions.nfl.handcuffs import insurance_note
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import LineupSlot, lineup_points
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game, NFLSource, Projection, active, by_club
from thefrontoffice.adapters.outbound.competitions.nfl.rules import (
    FANTASY_POSITIONS,
    SEASON_WEEKS,
    long_term,
    season_end,
)
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week, lineup_for
from thefrontoffice.domain.models import Action, Outlook, WeekAhead

logger = logging.getLogger(__name__)

WEEKS_AHEAD = 4
"""Far enough to see a bye cluster coming; further than that, projections are mostly a depth chart."""

SHORT_BY = 10.0
"""Points below the usual week that make one worth acting on: about a starter's worth."""

MIN_GAIN = 2.0
"""Points a pickup must add to the week to be worth a roster spot: less is a coin flip, not a fix."""

FIXES_TRIED = 40
"""Free agents tried for a short week, best projection first: past that the wire is nobody's start."""


def build(
    client: NFLSource,
    state: Week,
    schedule: Mapping[int, Sequence[Game]],
    signable: Callable[[str], bool],
    keep: Collection[str] = (),
    adds: Collection[str] = (),
    drops: Collection[str] = (),
) -> Outlook:
    """Each of the next weeks, soonest first, with a fix for any that is short.

    `signable` says whether a player could be added at all — on an NFL roster,
    at a position the league scores — which is the provider's rule, not this one's.
    `keep` is who a fix must not drop: whoever the rest of the to-do list already moves or drops.
    `adds` and `drops` are the to-do list's own pickups and drops: the weeks ahead are read on the roster
    they leave, so a slot a listed pickup already fills is not short, and its fix goes to the one that is.
    """
    weeks = weeks_ahead(state)
    if not weeks:
        return Outlook()
    playing = {week: set(by_club(games)) for week, games in schedule.items()}
    held = [pid for pid in active(state.roster) if pid not in drops] + [pid for pid in adds if pid not in drops]
    projections = projected(client, state, weeks)

    def lineup(ids: list[str], week: int) -> list[LineupSlot]:
        return available_lineup(state, ids, projections[week])

    lineups = {week: lineup(held, week) for week in weeks}
    usual = statistics.median(lineup_points(slots) for slots in lineups.values())
    # A regular is somebody the best lineup uses in most of these weeks: who a
    # short week is short of, and who is never the one to drop.
    # Asked as if everyone were fit, so a starter ruled out for a while is still one of yours.
    healthy = [lineup_for(state, held, projections[week]) for week in weeks]
    starts = [slot.player.player_id for slots in healthy for slot in slots if slot.player]
    regulars = {pid for pid in set(starts) if starts.count(pid) * 2 >= len(weeks)}
    # Never the one to drop: a regular, or anyone the lineup leans on in one of these weeks.
    needed_soon = regulars | {slot.player.player_id for slots in lineups.values() for slot in slots if slot.player}

    ahead = []
    for week in weeks:
        points = lineup_points(lineups[week])
        # Asked of every regular rather than of those the lineup left out: a
        # quarterback on bye with nobody behind him still fills the slot, at nought.
        away = {
            pid: why for pid in held if pid in regulars and (why := _why(pid, state, week, playing.get(week, set())))
        }
        row = WeekAhead(
            week=week,
            points=points,
            short_by=usual - points,
            missing=list(away.values()),
            short=points < usual - SHORT_BY,
        )
        if row.short:
            # Somebody for the positions the week is without, not a better
            # kicker: that is a different question, asked every week.
            needed = {meta.position if (meta := state.players.get(pid)) else "" for pid in away}
            available = [
                p
                for pid, p in projections[week].items()
                if pid not in state.owned
                and pid not in adds
                and p.position in needed
                and p.opponent
                and not long_term(p.injury_status)
                and signable(pid)
            ]
            row = _fixed(
                row,
                state,
                held,
                available,
                lambda ids, week: lineup_points(lineup(ids, week)),
                needed_soon | set(away) | set(keep),
            )
        ahead.append(row)
    return Outlook(usual=usual, weeks=ahead)


def weeks_ahead(state: Week) -> list[int]:
    """The `WEEKS_AHEAD` weeks after this one, none past the regular season."""
    return list(range(state.week + 1, min(state.week + WEEKS_AHEAD, SEASON_WEEKS) + 1))


def projected(client: NFLSource, state: Week, weeks: Sequence[int]) -> dict[int, Mapping[str, Projection]]:
    """Each of `weeks`' projections, in the league's scoring."""
    league = state.league
    return {
        week: client.get_projections(state.season, week, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules)
        for week in weeks
    }


def available_lineup(state: Week, ids: Sequence[str], projections: Mapping[str, Projection]) -> list[LineupSlot]:
    """The best lineup of `ids` on `projections`, nobody whose ruling reaches past this week in it."""
    return lineup_for(state, [pid for pid in ids if not _ruled_out(pid, state)], projections)


def weeks_left(client: NFLSource, state: Week) -> dict[int, Mapping[str, Projection]] | None:
    """Each week after this one through the league's championship, with its projections; None where any would not load.

    Empty where none is left after this one. A sum missing a week reads as a
    player worth less, not as a hole, so a week that fails fails them all.
    """
    weeks = list(range(state.week + 1, season_end(state.league) + 1))
    if not weeks:
        return {}
    league = state.league
    batch = client.get_projections_bulk(
        state.season, weeks, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
    )
    if batch.failures:
        logger.warning(f"Leaving out the rest of the season: weeks {sorted(batch.failures)} would not load")
        return None
    return dict(batch.values)


def rates(ahead: Mapping[int, Mapping[str, Projection]]) -> dict[str, float]:
    """Each player's projected points a game over the weeks `ahead` (`weeks_left`), counting only the weeks he is
    projected in: a bye or a week out says nothing about what he scores when he plays."""
    projected: dict[str, list[float]] = {}
    for projections in ahead.values():
        for pid, p in projections.items():
            if p.points > 0:
                projected.setdefault(pid, []).append(p.points)
    return {pid: sum(points) / len(points) for pid, points in projected.items()}


def projected_weeks(ahead: Mapping[int, Mapping[str, Projection]]) -> dict[str, tuple[int, ...]]:
    """The weeks `ahead` (`weeks_left`) each player is projected in, in order: the weeks `rates` counts."""
    found: dict[str, list[int]] = {}
    for week in sorted(ahead):
        for pid, p in ahead[week].items():
            if p.points > 0:
                found.setdefault(pid, []).append(week)
    return {pid: tuple(weeks) for pid, weeks in found.items()}


def rest_of_season(client: NFLSource, state: Week) -> dict[str, float] | None:
    """Each player's projected points from next week through the league's championship week, by player id.

    The weeks after this one, because this week is the Proj column beside it;
    through `rules.season_end`, because a manager's season runs to the final —
    a pickup's playoff weeks are the ones he is added for. A week he byes or is
    not projected in adds nothing, which is what a bye costs. Where no week of
    the league's is left after this one, this week alone. None where any week
    would not load (see `weeks_left`).
    """
    ahead = weeks_left(client, state)
    if ahead is None:
        return None
    if not ahead:
        return {pid: p.points for pid, p in state.projections.items()}
    totals: dict[str, float] = {}
    for projections in ahead.values():
        for pid, p in projections.items():
            totals[pid] = totals.get(pid, 0.0) + p.points
    return {pid: round(points, 2) for pid, points in totals.items()}


def _ruled_out(player_id: str, state: Week) -> bool:
    """Whether his current ruling reaches into the weeks ahead: a long one does; a plain Out is for this week's game."""
    meta = state.players.get(player_id)
    return meta is not None and long_term(meta.injury_status)


def _why(player_id: str, state: Week, week: int, playing: set[str]) -> str:
    """'Josh Allen (bye)': who, and why the lineup goes without him; empty where he is available."""
    meta = state.players.get(player_id)
    name = meta.name if meta else player_id
    if playing and (meta is None or meta.team not in playing):
        return f"{name} (bye)"
    return f"{name} ({meta.injury_status.lower()})" if meta and _ruled_out(player_id, state) else ""


def _fixed(
    row: WeekAhead,
    state: Week,
    held: list[str],
    available: Sequence[Projection],
    best: Callable[[list[str], int], float],
    keep: set[str],
) -> WeekAhead:
    """The week with the free agent who adds most to it, and who makes room for him."""
    tried = sorted(available, key=lambda p: -p.points)[:FIXES_TRIED]
    gains = [(best([*held, p.player_id], row.week) - row.points, p) for p in tried]
    gain, pick = max(gains, key=lambda pair: pair[0], default=(0.0, None))
    if pick is None or gain < MIN_GAIN:
        return row
    fix = f"Pick up {pick.name} ({pick.position}, {pick.team}), {pick.points:.2f} proj"
    if len(held) >= state.league.roster_spots:
        # Never a regular, nor one who is only away for the week.
        drop = drop_candidate(state, (p for p in state.projected if p.player_id in held), keep)
        if drop:
            note = insurance_note(state, drop)
            fix += f", drop {drop.name}" + (f" ({note})" if note else "")
    return row.model_copy(update={"fix": fix, "gain": round(gain, 2)})


def to_do(ahead: Outlook, state: Week) -> Item | None:
    """Next week, as a to-do item, where byes and injuries leave it short: while a waiver run can still fix it.

    Only next week: the weeks after stay on My team, and next week is the one
    the to-do list can act on. It names the byes itself, so it stands in for
    that week's bye items rather than sitting beside them.
    """
    week = next((w for w in ahead.weeks if w.week == state.week + 1 and w.short), None)
    if week is None or ahead.usual is None:
        return None
    without = f", without {join(week.missing)}" if week.missing else ""
    fix = f" {week.fix}, +{week.gain:.2f}." if week.fix else " No free agent fixes it; look at a trade."
    return Item(
        "short",
        Action(
            kind="waiver" if week.fix else "trade",
            urgency="later",
            title=f"Week {week.week} is short",
            reason=f"Best lineup projects {week.points:.2f} vs {ahead.usual:.2f} usual{without}.{fix}",
            when=f"week {week.week}",
            key=f"short:{week.week}",
        ),
    )
