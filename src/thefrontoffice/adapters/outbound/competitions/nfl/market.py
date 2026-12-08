"""The trades worth offering: one or two of yours for one of theirs, near even in worth.

A trade nobody will accept is not advice, so the search starts from what
makes one acceptable: what each side gets is worth near what it gives, each player
priced by his points over the best of his position on the waiver wire. A
manager still chasing a playoff place also wants his starters to come out
ahead, and which managers are still chasing one is the season engine's to
say, so each trade carries what it does to their starters and leaves that
judgment there.

What a trade is worth to you is in two parts: the regular season left, which
the season engine plays out for your playoff chance, and the playoff weeks
themselves, which no simulation of the table reaches. A team already safe
trades for both, summed over the weeks left (`MarketEngine`).

What you get must start for you, in most of those weeks: a lineup's worth
counts a backup's cover for a starter's missed weeks, and that cover alone
would trade a receiver for a quarterback who never plays.

Two for one where one alone is not enough: depth given up for a better
starter, the deal a deadline is made of. The roster spot it frees is named,
with the free agent who would help your lineup most in it, but not counted in
the trade's worth: a spot is one a drop could open anyway, so crediting the
pickup to the trade would price a waiver move as if only the trade allowed it.

Every player is priced at his projection bent by his form (`form.py`), for
the season the trades are measured against as much as for the trades: a
league priced one way and a trade another would credit the trade with the
difference.
"""

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

from thefrontoffice.adapters.outbound.competitions.nfl import form, perceived
from thefrontoffice.adapters.outbound.competitions.nfl.league import SeasonModel, last_week, season_model
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game, NFLSource, Projection, Team, active
from thefrontoffice.adapters.outbound.competitions.nfl.rules import FANTASY_POSITIONS, STREAMED
from thefrontoffice.adapters.outbound.competitions.nfl.slump import slump
from thefrontoffice.adapters.outbound.competitions.nfl.week import Scoreboard, Week, lineup_for
from thefrontoffice.adapters.outbound.competitions.perceived import FORGETFUL, RankLog
from thefrontoffice.adapters.outbound.competitions.trades import FAIR_SHARE, counters, offers
from thefrontoffice.domain.errors import PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import (
    Offer,
    PerceivedMarket,
    TeamWeek,
    TradeMarket,
    TradeOption,
    TradeWindow,
    by_names,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Weeks:
    """The weeks a trade changes: the regular season left after this one, and the playoffs."""

    regular: list[int]
    playoffs: list[int]

    @property
    def every(self) -> list[int]:
        return self.regular + self.playoffs


@dataclass(frozen=True)
class _Market:
    """The season a trade is priced against, every player bent by his form, and how to price one."""

    model: SeasonModel
    weeks: _Weeks
    mine: Team
    found: Mapping[str, form.Form]
    pickup: Callable[[list[str], int], str]
    perceived: PerceivedMarket
    """How the league's managers see its players (`perceived.py`): what the other side would take."""


def build(
    client: NFLSource, state: Week, seed: int, scoreboard: Scoreboard | None = None, ranks: RankLog = FORGETFUL
) -> TradeMarket | None:
    """The season, and every trade near even in worth that improves your lineup; None once trading is over.

    A trade lands after the league's review, so it changes the weeks after
    this one: this week's lineups are already set.
    """
    market = _open(client, state, seed, scoreboard, ranks)
    if market is None:
        return None
    model, weeks = market.model, market.weeks
    worth = _over_the_wire(model, weeks.every)
    options: list[TradeOption] = []
    for theirs in model.rosters:
        if theirs.roster_id != market.mine.roster_id:
            options += _with(market, state, worth, theirs)
    logger.info(f"Found {len(options)} trades near even in worth that help your lineup")
    return _market(market, options)


def offer(
    client: NFLSource,
    state: Week,
    seed: int,
    offered: Offer,
    scoreboard: Scoreboard | None = None,
    ranks: RankLog = FORGETFUL,
) -> TradeMarket | None:
    """The season, with the trade `offered` priced as its only option; None once trading is over.

    Raises:
        TeamNotFoundError: no other roster in the league has the offer's team id.
        PlayerNotFoundError: a player is not on the roster the offer names him on.
    """
    market = _open(client, state, seed, scoreboard, ranks)
    if market is None:
        return None
    theirs = _partner(market, offered)
    mean = _cached(market.model, state)
    option = _priced(market, state, mean, theirs, offered.giving_ids, offered.receiving_ids)
    return _market(market, [option])


COUNTERS_KEPT = 12
"""The counters handed on to be played out against the season, the best for you first: each costs a simulation."""


def counter(
    client: NFLSource,
    state: Week,
    seed: int,
    offered: Offer,
    scoreboard: Scoreboard | None = None,
    ranks: RankLog = FORGETFUL,
) -> TradeMarket | None:
    """The season, with the counters to `offered` that help your lineup as its options (`trades.counters`), none
    giving an untouchable, each saying how it moves the other side's lineup at each position; None once trading is
    over.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: as `offer` raises them.
    """
    market = _open(client, state, seed, scoreboard, ranks)
    if market is None:
        return None
    theirs = _partner(market, offered)
    mean = _cached(market.model, state)
    weeks = market.weeks
    moves = counters(
        offered.giving_ids,
        offered.receiving_ids,
        _tradeable(market.mine, state),
        _tradeable(theirs, state),
        state.untouchable,
    )
    found = []
    for give, get in moves:
        option = _priced(market, state, mean, theirs, give, get)
        gain = option.points * len(weeks.regular) + (option.playoff_points or 0.0) * len(weeks.playoffs)
        if gain > 0:
            found.append(option)
    found.sort(key=lambda option: -(option.playoff_points or option.points))
    kept = [
        replace(option, their_margins=_positions(market, state, theirs, option)) for option in found[:COUNTERS_KEPT]
    ]
    logger.info(f"Found {len(found)} counters that help your lineup of {len(moves)} tried")
    return _market(market, kept)


SHOPPED_KEPT = 12
"""The trades giving a shopped player handed on to be played out against the season, the best for you first."""


def shop(
    client: NFLSource,
    state: Week,
    seed: int,
    player_id: str,
    team_id: str | None = None,
    scoreboard: Scoreboard | None = None,
    ranks: RankLog = FORGETFUL,
) -> TradeMarket | None:
    """The season, with the trades giving `player_id` that help your lineup as its options — with every other
    roster, or `team_id` alone — each saying how it moves the other side's lineup at each position; None once
    trading is over.

    Raises:
        TeamNotFoundError: `team_id` names no other roster in the league.
        PlayerNotFoundError: `player_id` is not on your roster's active players.
    """
    market = _open(client, state, seed, scoreboard, ranks)
    if market is None:
        return None
    others = [r for r in market.model.rosters if r.roster_id != market.mine.roster_id]
    partners = others if team_id is None else [r for r in others if str(r.roster_id) == team_id]
    if not partners:
        raise TeamNotFoundError(team_id=team_id or "other than yours")
    if player_id not in _tradeable(market.mine, state):
        raise PlayerNotFoundError([player_id])
    worth = _over_the_wire(market.model, market.weeks.every)
    by_id = {str(r.roster_id): r for r in partners}
    found = [option for theirs in partners for option in _with(market, state, worth, theirs, shopping=player_id)]
    found.sort(key=lambda option: -(option.playoff_points or option.points))
    kept = [
        replace(option, their_margins=_positions(market, state, by_id[option.team_id], option))
        for option in found[:SHOPPED_KEPT]
    ]
    logger.info(f"Found {len(found)} trades giving {player_id} that help your lineup")
    return _market(market, kept)


def _partner(market: _Market, offered: Offer) -> Team:
    """The offer's other roster, once both sides are where it says.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: as `offer` raises them.
    """
    theirs = next(
        (
            r
            for r in market.model.rosters
            if str(r.roster_id) == offered.team_id and r.roster_id != market.mine.roster_id
        ),
        None,
    )
    if theirs is None:
        raise TeamNotFoundError(team_id=offered.team_id)
    missing = [pid for pid in offered.giving_ids if pid not in active(market.mine)]
    missing += [pid for pid in offered.receiving_ids if pid not in active(theirs)]
    if missing:
        raise PlayerNotFoundError(missing)
    return theirs


def _positions(market: _Market, state: Week, theirs: Team, option: TradeOption) -> tuple[tuple[str, float], ...]:
    """How a trade moves the other side's best lineup at each position, a week on average over the weeks left."""
    held = active(theirs)
    after = [pid for pid in held if pid not in option.receiving_ids] + list(option.giving_ids)
    moved: dict[str, float] = {}
    weeks = market.weeks.every
    for week in weeks:
        for sign, ids in ((-1.0, held), (1.0, after)):
            for slot in lineup_for(state, ids, market.model.projections[week]):
                if slot.player is not None:
                    position = slot.player.position
                    moved[position] = moved.get(position, 0.0) + sign * slot.points / len(weeks)
    return tuple(sorted(moved.items()))


def window(state: Week, schedule: Mapping[int, Sequence[Game]]) -> TradeWindow:
    """Whether the league takes trades this week: none once the week its settings name as the deadline is played,
    or the regular season is. The deadline's day is the last game of that week, where the schedule has it."""
    last = state.league.trade_deadline
    days = [game.date for game in schedule.get(last, [])] if last else []
    return TradeWindow.reading(
        deadline=date.fromisoformat(max(days)) if days else None,
        deadline_passed=bool(last) and state.week > last,
        season_under_way=state.week > 0,
        regular_season_over=state.week >= state.league.playoff_week_start,
    )


def _open(client: NFLSource, state: Week, seed: int, scoreboard: Scoreboard | None, ranks: RankLog) -> _Market | None:
    """The season a trade made now is priced against; None past the deadline or with no regular week left."""
    if not window(state, {}).open:
        return None
    model = season_model(client, state, seed, scoreboard)
    if model is None:
        return None
    mine = next((r for r in model.rosters if r.roster_id == state.roster.roster_id), None)
    regular = [week for week in model.projections if week > state.week]
    if not regular or mine is None:
        return None

    model, weeks = _with_playoffs(client, state, model, regular)
    # The platform's own projections, before form bends them: the ranking a manager is shown.
    seen = perceived.perceived(client, state, model.projections, weeks.every, log=ranks)
    found = form.forms(state.evidence, model.projections, weeks.every)
    model = _formed(model, state, found)
    return _Market(
        model=model, weeks=weeks, mine=mine, found=found, pickup=_pickup(model, state, weeks), perceived=seen
    )


def _market(market: _Market, options: Sequence[TradeOption]) -> TradeMarket:
    return TradeMarket(
        season=market.model.season,
        options=tuple(options),
        regular_weeks=len(market.weeks.regular),
        playoff_weeks=len(market.weeks.playoffs),
        perceived=market.perceived,
    )


def _with_playoffs(
    client: NFLSource, state: Week, model: SeasonModel, regular: list[int]
) -> tuple[SeasonModel, _Weeks]:
    """The model with the playoff weeks' projections added, where the platform has published them."""
    league = state.league
    playoffs: dict[int, Mapping[str, Projection]] = {}
    for week in range(league.playoff_week_start, last_week(state) + 1):
        projections = client.get_projections(
            state.season, week, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
        )
        # A week nobody has projected yet would price every trade at nothing.
        if projections:
            playoffs[week] = projections
    model = replace(model, projections={**model.projections, **playoffs})
    return model, _Weeks(regular=regular, playoffs=list(playoffs))


def _formed(model: SeasonModel, state: Week, found: Mapping[str, form.Form]) -> SeasonModel:
    """The model with every player priced by his form, and the season's rows rescored to match."""
    if not found:
        return model
    model = replace(model, projections=form.bent(model.projections, found))
    rosters = {str(roster.roster_id): active(roster) for roster in model.rosters}
    scoring = tuple(
        replace(row, mean=model.mean(state, rosters[row.team_id], row.week))
        # A week under way is its score so far, which no form changes.
        if row.team_id in rosters and not (model.live and row.week == state.week)
        else row
        for row in model.season.scoring
    )
    return replace(model, season=replace(model.season, scoring=scoring))


def _per_week(mean: Callable[[frozenset[str], int], float]) -> Callable[[Iterable[str], Sequence[int]], float]:
    """A lineup's average week over some weeks, from `mean` (a lineup's worth in one week): nought over none."""

    def per_week(ids: Iterable[str], over: Sequence[int]) -> float:
        held = frozenset(ids)
        return sum(mean(held, week) for week in over) / len(over) if over else 0.0

    return per_week


def _with(
    market: _Market, state: Week, worth: Callable[[str], float], theirs: Team, shopping: str | None = None
) -> list[TradeOption]:
    """Every trade with this team that improves your lineup and is near even in worth, best for you first; with
    `shopping`, only those giving that player of yours."""
    model, weeks, mine = market.model, market.weeks, market.mine
    mean = _cached(model, state)
    per_week = _per_week(mean)

    my_ids = [pid for pid in _tradeable(mine, state) if pid not in state.untouchable]
    their_ids = _tradeable(theirs, state)
    # Each lineup from who can start in it: a reserve or taxi player stays where he is.
    my_held = active(mine)
    my_now = per_week(my_held, weeks.every)
    # Losing a player never helps a lineup, so a trade can only help you if
    # what you get improves it on its own; that alone prunes most of theirs.
    # He must also start for you: the lineup's worth counts a backup's cover
    # for the weeks a starter misses, but cover is no reason to trade a player
    # away. Giving players only opens slots, so one who starts beside your
    # whole roster starts after any trade.
    wanted = [
        pid
        for pid in their_ids
        if per_week([*my_held, pid], weeks.every) > my_now and _starts(model, state, [*my_held, pid], pid, weeks.every)
    ]

    options = []
    for get in wanted:
        for give in offers(my_ids, worth, worth(get)):
            if (shopping is not None and shopping not in give) or _overpays(give, worth, worth(get)):
                continue
            # A player shopped is pitched to them: never for a name they would not give him for.
            if shopping is not None and by_names(market.perceived, [get], give) == "long_shot":
                continue
            mine_after = [pid for pid in my_held if pid not in give] + [get]
            if per_week(mine_after, weeks.every) <= my_now:
                continue
            options.append(_priced(market, state, mean, theirs, give, [get]))
    return sorted(options, key=lambda option: -(option.playoff_points or option.points))


def _priced(
    market: _Market,
    state: Week,
    mean: Callable[[frozenset[str], int], float],
    theirs: Team,
    give: Sequence[str],
    get: Sequence[str],
) -> TradeOption:
    """One trade as it stands, whatever it does to either side: what each lineup gains, and the season's rows."""
    weeks, mine = market.weeks, market.mine
    per_week = _per_week(mean)
    my_held, their_held = active(mine), active(theirs)
    mine_after = [pid for pid in my_held if pid not in give] + list(get)
    theirs_after = [pid for pid in their_held if pid not in get] + list(give)
    names = {pid: meta.name for pid in [*give, *get] if (meta := state.players.get(pid))}
    labels = slumped(state, [*give, *get])
    freed = len(give) - len(get)
    return TradeOption(
        team_id=str(theirs.roster_id),
        giving=tuple(_label(pid, state) for pid in give),
        receiving=tuple(_label(pid, state) for pid in get),
        giving_ids=tuple(give),
        receiving_ids=tuple(get),
        points=per_week(mine_after, weeks.regular) - per_week(my_held, weeks.regular),
        their_points=per_week(theirs_after, weeks.every) - per_week(their_held, weeks.every),
        playoff_points=per_week(mine_after, weeks.playoffs) - per_week(my_held, weeks.playoffs)
        if weeks.playoffs
        else None,
        pickup=_label(added, state) if freed > 0 and (added := market.pickup(mine_after, freed)) else "",
        form=form.said(market.found, [*give, *get], names, labels),
        scoring=tuple(
            TeamWeek(
                team_id=str(roster.roster_id),
                week=week,
                mean=mean(frozenset(ids), week),
                spread=market.model.spread,
            )
            for roster, ids in ((mine, mine_after), (theirs, theirs_after))
            for week in weeks.regular
        ),
    )


def slumped(state: Week, player_ids: Iterable[str]) -> dict[str, str]:
    """Each player the week plan calls in trouble (`slump.slump`), by id: 'Slump: 4.95/g L4 vs 11.90 proj', said
    beside his price on a trade — which his form already bends (`form.forms`), as the week's call does not."""
    return {
        pid: f"{sunk.label}: {sunk.short()}"
        for pid in player_ids
        if (projection := state.projections.get(pid)) is not None and (sunk := slump(state, projection)) is not None
    }


def _overpays(give: Sequence[str], worth: Callable[[str], float], asked: float) -> bool:
    """Whether you give more than they could ask back: the fair share's floor, held from your side too.

    Here and not in `offers`: a category week has no lineup that turns worth into
    points, and a player who sits there can be worth trading at any price for
    one who plays an empty night. A football lineup starts a player every week
    or none, so worth over the wire is the whole of what a trade moves.
    """
    return FAIR_SHARE * sum(worth(pid) for pid in give) > asked


def _starts(model: SeasonModel, state: Week, held: list[str], player_id: str, weeks: Sequence[int]) -> bool:
    """Whether he is in the best lineup these players make in most of these weeks.

    Most, not any: a quarterback who starts only in your starter's bye week is a backup.
    A superflex slot starts a second quarterback, so there he counts.
    """
    started = sum(
        any(
            slot.player and slot.player.player_id == player_id
            for slot in lineup_for(state, held, model.projections[week])
        )
        for week in weeks
    )
    return 2 * started > len(weeks)


def _cached(model: SeasonModel, state: Week) -> Callable[[frozenset[str], int], float]:
    """`model.mean`, kept per roster and week: the search asks the same lineup again and again."""
    seen: dict[tuple[frozenset[str], int], float] = {}

    def mean(ids: frozenset[str], week: int) -> float:
        if (ids, week) not in seen:
            # Sorted, so a tie in the lineup breaks the same way whatever the set's order.
            seen[ids, week] = model.mean(state, sorted(ids), week)
        return seen[ids, week]

    return mean


def _pickup(model: SeasonModel, state: Week, weeks: _Weeks) -> Callable[[list[str], int], str]:
    """Names the free agent who would help a lineup most in the roster spots a trade frees, if any would.

    The best free agent at each position is tried, and named only if he
    improves the lineup.
    """
    rostered = {pid for roster in model.rosters for pid in roster.player_ids}
    totals: dict[str, float] = {}
    positions: dict[str, str] = {}
    for week in weeks.every:
        for pid, projection in model.projections[week].items():
            if pid not in rostered and projection.position not in STREAMED:
                totals[pid] = totals.get(pid, 0.0) + projection.points
                positions[pid] = projection.position
    best: dict[str, str] = {}
    for pid, total in totals.items():
        if total > totals.get(best.get(positions[pid], ""), 0.0):
            best[positions[pid]] = pid
    candidates = list(best.values())
    mean = _cached(model, state)

    def score(ids: Iterable[str]) -> float:
        held = frozenset(ids)
        return sum(mean(held, week) for week in weeks.every)

    def fill(after: list[str], freed: int) -> str:
        if freed < 1 or not candidates:
            return ""
        top = max(candidates, key=lambda pid: score([*after, pid]))
        return top if score([*after, top]) > score(after) else ""

    return fill


def _over_the_wire(model: SeasonModel, weeks: list[int]) -> Callable[[str], float]:
    """What a player is worth across these weeks: his projected points over the best free agent at his position.

    The wire is what a manager can have for nothing, so a player is worth only
    what he scores beyond it — a fourth quarterback, however good, is worth
    little to anyone.
    """
    rostered = {pid for roster in model.rosters for pid in roster.player_ids}
    wire: dict[tuple[int, str], float] = {}
    for week in weeks:
        for pid, projection in model.projections[week].items():
            if pid not in rostered:
                key = (week, projection.position)
                wire[key] = max(wire.get(key, 0.0), projection.points)

    def worth(player_id: str) -> float:
        total = 0.0
        for week in weeks:
            projection = model.projections[week].get(player_id)
            if projection:
                total += max(0.0, projection.points - wire.get((week, projection.position), 0.0))
        return total

    return worth


def _tradeable(roster: Team, state: Week) -> list[str]:
    """Players who could move: not those in injured reserve or taxi, whose slot would not follow them, nor a streamer."""
    return [pid for pid in active(roster) if not ((meta := state.players.get(pid)) and meta.position in STREAMED)]


def _label(player_id: str, state: Week) -> str:
    meta = state.players.get(player_id)
    if meta is None:
        return player_id
    return f"{meta.name} ({meta.position})" if meta.position else meta.name
