"""How a football league's managers see its players: the names a trade is priced on (`PerceivedMarket`).

Four public signals, each read as an overall pick, and their median (`blended`) — two from before the season,
two from it, so neither a draft-day reach nor a hot month outweighs the other:

- **The league's draft.** Where its own managers took him: their revealed price. A keeper's pick is what he cost,
  not what he is worth, so a keeper or dynasty league is read back through the seasons it continues, to the
  draft that took him from the pool. A rookie-only draft prices nobody against the pool, and an auction's order is
  its prices'.
- **ADP.** Where drafts across the platform take him, in this kind of league (`adp_kind`).
- **His season.** His place at his position by the league's own points to date, read as the pick that place goes
  at (`slotted`): the fifth receiver is priced as drafts price the fifth receiver, not beside quarterbacks, who
  outscore everyone, nor kickers.
- **His rest of season.** His place at his position by the platform's projections for the weeks left, read the
  same way: the ranking the platform shows a manager now.

A player missing a signal — undrafted, without an ADP, hurt all season — is read on those he has. The league's
completed trades are each side as one team gave it, priced on the ranks of the week each went through.
"""

import logging
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions.nfl.model import LeagueRules, NFLSource, Pick, Projection
from thefrontoffice.adapters.outbound.competitions.nfl.rules import FANTASY_POSITIONS, season_end
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week, weeks_played
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import PerceivedMarket, blended

logger = logging.getLogger(__name__)

SEASONS_BACK = 3
"""How many seasons a keeper or dynasty league is read back through for the draft that took a kept player."""

SUPERFLEX = ("QB", "SUPER_FLEX")
"""The slots a quarterback starts in: two or more make a league whose drafts take quarterbacks early."""

ADP_FORMATS = {"pts_ppr": "ppr", "pts_half_ppr": "half_ppr", "pts_std": "std"}
"""The platform's ADP kind for each scoring format."""


def adp_kind(league: LeagueRules) -> str:
    """Which of the platform's ADPs prices this league's players: its scoring's, a superflex league's `2qb`, and a
    dynasty league's own."""
    superflex = sum(slot in SUPERFLEX for slot in league.starting_slots) > 1
    kind = "2qb" if superflex else ADP_FORMATS[league.scoring_format]
    return f"dynasty_{kind}" if league.dynasty else kind


def draft_order(picks: Sequence[Pick]) -> dict[str, float]:
    """Each player one draft took from the pool, by the place it took him at: an auction's by price, highest first;
    none of a keeper's, which says what he cost; none at all from a draft that took only rookies."""
    taken = [pick for pick in picks if not pick.keeper]
    if not taken or all(pick.rookie for pick in taken):
        return {}
    if any(pick.amount for pick in taken):
        taken = sorted(taken, key=lambda pick: -pick.amount)
        return {pick.player_id: float(place) for place, pick in enumerate(taken, start=1)}
    return {pick.player_id: float(pick.pick_no) for pick in taken}


@dataclass(frozen=True)
class Drafted:
    """What the league's drafts say of its players."""

    places: dict[str, float]
    """Where they took each player from the pool, by id (`draft_order`)."""
    prices: tuple[float, ...] = ()
    """What this season's auction paid for each player it took from the pool, highest first; none for a draft taken
    in turn: the prices managers set themselves, which the curve pricing names is fit to."""


def drafted(client: NFLSource, league: LeagueRules) -> Drafted:
    """Where the league's drafts took each player: this season's, then — in a league that continues one — each
    season before it, up to `SEASONS_BACK`, for a player this season's did not take from the pool; and what this
    season's auction paid. A draft that will not load is left out."""
    found: dict[str, float] = {}
    prices: tuple[float, ...] = ()
    current: LeagueRules | None = league
    for _ in range(SEASONS_BACK + 1):
        if current is None:
            break
        if current.draft_id:
            try:
                picks = client.get_draft_picks(current.draft_id)
            except FrontOfficeError as e:
                logger.warning(f"Reading names without the {current.season} draft, which would not load: {e}")
                picks = []
            for pid, place in draft_order(picks).items():
                found.setdefault(pid, place)
            if current is league:
                prices = tuple(sorted((float(p.amount) for p in picks if p.amount and not p.keeper), reverse=True))
        current = _previous(client, current)
    return Drafted(places=found, prices=prices)


def _previous(client: NFLSource, league: LeagueRules) -> LeagueRules | None:
    if not league.previous_league_id:
        return None
    try:
        return client.get_league(league.previous_league_id)
    except FrontOfficeError as e:
        logger.warning(f"Reading names without the seasons before {league.season}, which would not load: {e}")
        return None


def adp(client: NFLSource, league: LeagueRules) -> dict[str, float]:
    """Where drafts across the platform take each player in this kind of league (`adp_kind`); none where it will
    not load."""
    kind = adp_kind(league)
    try:
        found = client.get_adp(league.season)
    except FrontOfficeError as e:
        logger.warning(f"Reading names without the platform's ADP, which would not load: {e}")
        return {}
    return {pid: kinds[kind] for pid, kinds in found.items() if kind in kinds}


def slotted(
    points: Mapping[str, float], positions: Mapping[str, str], reference: Mapping[str, float]
) -> dict[str, float]:
    """Each player's place at his position by `points`, read as the overall place `reference` gives the player at
    that place at that position: the fifth receiver by points is priced as the fifth receiver by ADP. A player
    deeper at his position than `reference` reaches has no place; with no reference at all, the places are overall.
    A player who scored nothing has none either."""
    scored = sorted(((pts, pid) for pid, pts in points.items() if pts > 0), reverse=True)
    if not reference:
        return {pid: float(place) for place, (_, pid) in enumerate(scored, start=1)}
    slots: dict[str, list[float]] = defaultdict(list)
    for pid, place in reference.items():
        if pid in positions:
            slots[positions[pid]].append(place)
    for places in slots.values():
        places.sort()
    found: dict[str, float] = {}
    seen: dict[str, int] = defaultdict(int)
    for _, pid in scored:
        position = positions.get(pid, "")
        nth = seen[position]
        seen[position] += 1
        if nth < len(slots.get(position, [])):
            found[pid] = slots[position][nth]
    return found


@dataclass(frozen=True)
class Traded:
    """One of the league's completed trades: each side as one team gave it, and the week it went through — what
    the season's ranks are read up to (`through`) to price it as its managers saw it."""

    sides: tuple[tuple[str, ...], tuple[str, ...]]
    week: int


def completed(client: NFLSource, state: Week) -> list[Traded]:
    """The league's completed trades this season with a player on each side, oldest first; a week that will not
    load is left out. A trade of draft picks alone, or among three teams, prices no two sides against each other."""
    batch = client.get_transactions_bulk(state.league.league_id, list(range(1, state.week + 1)))
    for week, error in batch.failures.items():
        logger.warning(f"Reading what managers accept without week {week}'s trades: {error}")
    found = []
    for week in sorted(batch.values):
        for move in batch.values[week]:
            if move.kind != "trade":
                continue
            got: dict[int, list[str]] = defaultdict(list)
            for pid, roster in move.adds.items():
                got[roster].append(pid)
            if len(got) == 2:
                first, second = got.values()
                found.append(Traded(sides=(tuple(first), tuple(second)), week=week))
    return found


def season_points(client: NFLSource, state: Week) -> dict[int, dict[str, float]]:
    """Each player's points in the league's scoring in each week played, by week; a week that will not load is
    left out."""
    league = state.league
    played = weeks_played(state.week, state.is_regular_season)
    if not played:
        return {}
    batch = client.get_nfl_game_lines(
        state.season, played, FANTASY_POSITIONS, league.scoring_format, league.scoring_rules
    )
    for week, error in batch.failures.items():
        logger.warning(f"Ranking seasons without week {week}, which would not load: {error}")
    return {
        week: {line.player_id: line.stats.get(league.scoring_format, 0.0) for line in lines}
        for week, lines in batch.values.items()
    }


def through(by_week: Mapping[int, Mapping[str, float]], before: int | None = None) -> dict[str, float]:
    """Each player's points summed over the weeks played, or only those before `before`."""
    total: dict[str, float] = defaultdict(float)
    for week, scored in by_week.items():
        if before is None or week < before:
            for pid, pts in scored.items():
                total[pid] += pts
    return dict(total)


def rest_of_season(projections: Mapping[int, Mapping[str, Projection]], weeks: Iterable[int]) -> dict[str, float]:
    """Each player's projected points summed over `weeks`."""
    total: dict[str, float] = defaultdict(float)
    for week in weeks:
        for pid, projection in projections.get(week, {}).items():
            total[pid] += projection.points
    return dict(total)


def ranked(ids: Collection[str], *signals: Mapping[str, float]) -> dict[str, float]:
    """Each of `ids`' perceived rank, the median of the signals he has (`blended`); a player with none is left
    out, to read as the last one rostered."""
    found = {pid: blended([signal[pid] for signal in signals if pid in signal]) for pid in ids}
    return {pid: rank for pid, rank in found.items() if rank is not None}


def perceived(
    client: NFLSource, state: Week, projections: Mapping[int, Mapping[str, Projection]], weeks: Sequence[int]
) -> PerceivedMarket:
    """How the league's managers see every rostered or lately traded player (see the module), and the trades they
    have completed, each with the ranks of its own week: the drafts and the season up to it, since nobody kept
    what was projected then; `projections` are the platform's own for `weeks`, the weeks left."""
    league = state.league
    draft, average = drafted(client, league), adp(client, league)
    positions = {pid: meta.position for pid, meta in state.players.items()}
    reference = average or draft.places
    by_week = season_points(client, state)

    def season(before: int | None = None) -> dict[str, float]:
        return slotted(through(by_week, before), positions, reference)

    ahead = slotted(rest_of_season(projections, weeks), positions, reference)
    trades = completed(client, state)
    ids = {pid for team in state.rosters for pid in team.player_ids}
    ids |= {pid for trade in trades for side in trade.sides for pid in side}
    held = sum(len(team.player_ids) for team in state.rosters)
    return PerceivedMarket(
        ranks=ranked(ids, draft.places, average, season(), ahead),
        rostered=league.roster_spots * league.total_rosters or held,
        completed=tuple(trade.sides for trade in trades),
        completed_ranks=tuple(
            ranked({pid for side in trade.sides for pid in side}, draft.places, average, season(trade.week))
            for trade in trades
        ),
        draft_prices=draft.prices,
        weeks_left=len(weeks),
    )


def today(client: NFLSource, state: Week) -> PerceivedMarket:
    """The league's perceived market read on its own, outside a trade search (`perceived`): the platform's
    projections for every week after this one to the league's last, a week that will not load left out."""
    league = state.league
    weeks = list(range(state.week + 1, season_end(league) + 1))
    batch = client.get_projections_bulk(
        state.season, weeks, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
    )
    for week, error in batch.failures.items():
        logger.warning(f"Ranking the rest of seasons without week {week}'s projections, which would not load: {error}")
    return perceived(client, state, batch.values, weeks)
