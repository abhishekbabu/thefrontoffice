"""How each manager plays, counted from the league's season of moves, and what a blind bid has taken to win.

Pure aggregation over the move log every competition already shows as its
activity, so it holds whatever the sport or platform:

- A **trade** is a move that gave players to more than one team. Its partners
  are each pair of those teams.
- An **add** is a player a team took off the wire: a free-agent add, a waiver
  claim or a transfer in. A trade's players are not adds.
- The **style** is read against the league's own spread, never a fixed count,
  so a quiet league's busiest trader still reads as its dealer:
  - *dealer*: trades at or above the league's top quarter (`DEALER_QUANTILE`),
    and at least `MIN_DEALER_TRADES`;
  - *streamer*: otherwise, more adds a week than the league's median manager;
  - *holder*: everyone else.
- A **suggested bid** is the least whole bid above `BEAT_SHARE` of the league's
  past winning bids at the player's position. With fewer than `MIN_BIDS` there,
  every position's bids stand in for it.
"""

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence

from thefrontoffice.domain.models import (
    ActivityRow,
    ManagerProfile,
    ManagerProfiles,
    ManagerStyle,
    MoveLog,
    PositionBids,
    TradePartner,
)

DEALER_QUANTILE = 0.75
"""The share of the league a dealer trades at least as often as."""

MIN_DEALER_TRADES = 2
"""One trade is a deal, not a habit: below this nobody reads as a dealer, however quiet the league."""

BEAT_SHARE = 0.7
"""The share of past winning bids a suggested bid is set above: a bid likely to win without overpaying for it."""

MIN_BIDS = 5
"""Winning bids a position needs for a suggestion of its own; with fewer, every position's bids stand in."""

SECONDS_A_DAY = 86_400


def profile(log: MoveLog) -> ManagerProfiles:
    """Every team's profile, most trades first, with the thresholds that styled them and the league's bids."""
    trades: Counter[str] = Counter()
    partners: dict[str, Counter[str]] = defaultdict(Counter)
    adds: dict[str, list[ActivityRow]] = defaultdict(list)
    for row in log.moves:
        receivers = _receivers(row)
        if len(receivers) > 1:
            for team in receivers:
                trades[team] += 1
                partners[team].update(other for other in receivers if other != team)
            continue
        for team in receivers:
            adds[team].extend(
                row for move in row.moves if move.change == "added" and move.player_id and move.manager == team
            )

    ids = {m.manager: m.team_id for row in log.moves for m in row.moves if m.manager and m.team_id}
    ids |= {team.name: team.team_id for team in log.teams if team.team_id}
    mine = {team.name for team in log.teams if team.is_mine}
    teams = list(dict.fromkeys([*(team.name for team in log.teams), *trades, *adds]))
    rates = {team: len(adds[team]) / log.weeks for team in teams}
    dealer = max(MIN_DEALER_TRADES, math.ceil(_quantile([trades[t] for t in teams], DEALER_QUANTILE)))
    streamer = _quantile(list(rates.values()), 0.5)

    def style(team: str) -> ManagerStyle:
        if trades[team] >= dealer:
            return "dealer"
        return "streamer" if rates[team] > streamer else "holder"

    profiles = [
        ManagerProfile(
            team=team,
            team_id=ids.get(team, ""),
            is_mine=team in mine,
            trades=trades[team],
            adds=len(adds[team]),
            adds_per_week=round(rates[team], 2),
            days_between_adds=_mean_gap(adds[team]),
            style=style(team),
            partners=[TradePartner(team=other, trades=n) for other, n in partners[team].most_common()],
        )
        for team in teams
    ]
    return ManagerProfiles(
        profiles=sorted(profiles, key=lambda p: (-p.trades, -p.adds_per_week)),
        weeks=log.weeks,
        dealer_trades=dealer,
        streamer_adds=round(streamer, 2),
        beat_share=BEAT_SHARE,
        bids=bid_guide(log.moves),
    )


def bid_guide(moves: Sequence[ActivityRow]) -> list[PositionBids]:
    """The winning blind bids by position, most bids first; empty where no move was won with one."""
    by_position: dict[str, list[int]] = defaultdict(list)
    for row in moves:
        if row.bid_value is None or len(_receivers(row)) != 1:
            continue
        added = next((m for m in row.moves if m.change == "added" and m.player_id), None)
        if added is not None and (position := primary(added.position)):
            by_position[position].append(row.bid_value)
    everyone = [bid for bids in by_position.values() for bid in bids]
    guide = []
    for position, bids in by_position.items():
        pooled = len(bids) < MIN_BIDS
        suggested, beats = suggest(everyone if pooled else bids)
        guide.append(
            PositionBids(
                position=position,
                bids=len(bids),
                median=float(statistics.median(bids)),
                top=max(bids),
                suggested=suggested,
                beats=beats,
                pooled=pooled,
            )
        )
    return sorted(guide, key=lambda g: (-g.bids, g.position))


def suggest(bids: Sequence[int], share: float = BEAT_SHARE) -> tuple[int, float]:
    """The least whole bid above `share` of `bids`, and the share of them it is in fact above (ties lift it)."""
    ordered = sorted(bids)
    beaten = ordered[max(0, math.ceil(share * len(ordered)) - 1)]
    bid = beaten + 1
    return bid, round(sum(b < bid for b in ordered) / len(ordered), 2)


def primary(position: str) -> str:
    """A player's first listed position — 'PG' of 'PG,SG' — which is what his bids are grouped under."""
    return position.replace("/", ",").split(",")[0].strip()


def _receivers(row: ActivityRow) -> list[str]:
    """The teams a move gave players to, in order: one for an add, two or more for a trade."""
    return list(dict.fromkeys(m.manager for m in row.moves if m.change == "added" and m.manager))


def _quantile(values: Sequence[float], q: float) -> float:
    """The nearest-rank `q` quantile; 0 for none."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def _mean_gap(rows: Sequence[ActivityRow]) -> float | None:
    """The mean days between one dated add and the next, one move adding several counting once."""
    instants = sorted({row.at for row in rows if row.at is not None})
    if len(instants) < 2:
        return None
    return round((instants[-1] - instants[0]).total_seconds() / SECONDS_A_DAY / (len(instants) - 1), 1)
