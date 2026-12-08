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
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime

from thefrontoffice.adapters.outbound.competitions import needs as shared_needs
from thefrontoffice.adapters.outbound.competitions.names import surname
from thefrontoffice.adapters.outbound.competitions.nfl.evidence import REGULAR, snap_share, took_the_field
from thefrontoffice.adapters.outbound.competitions.nfl.model import (
    LeagueRules,
    Matchup,
    NFLSource,
    Pick,
    PlayerInfo,
    Projection,
)
from thefrontoffice.adapters.outbound.competitions.nfl.rules import (
    EASTERN,
    FANTASY_POSITIONS,
    LONG_TERM,
    RULED_OUT,
    season_end,
)
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week, weeks_played
from thefrontoffice.adapters.outbound.competitions.perceived import (
    FORGETFUL,
    RankLog,
    Reported,
    keep_reports,
    kept_on,
    reported_on,
    weeks_out,
)
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import NameFactors, PastTrade, PerceivedMarket, blended

logger = logging.getLogger(__name__)

SEASONS_BACK = 3
"""How many seasons a keeper or dynasty league is read back through for the draft that took a kept player."""

FORM_WEEKS = 4
"""The weeks before a trade its players' form is read over: the month a manager has in mind."""

MOST_INFERRED = 3
"""The most weeks an injury inferred from games missed is read as lasting: a manager expects one so long to end."""

REGULAR_GAMES = 3
"""The games he played before a run of games missed that say whether he was a regular going into it: one partial game
before an injury does not make a starter a backup."""

NEEDS = 3
"""A team's weakest positions read as its needs: its three worst, as the live needs name."""

OUT_KEY = "out"
"""What the statuses kept each day are filed under in the rank log, beside each day's ADP."""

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


def adp(
    client: NFLSource, league: LeagueRules, log: RankLog = FORGETFUL, today: date | None = None
) -> dict[str, float]:
    """Where drafts across the platform take each player in this kind of league (`adp_kind`); none where it will
    not load. Kept in `log` once a day where `today` is given, so a trade made since is priced on its own day's."""
    kind = adp_kind(league)
    try:
        found = client.get_adp(league.season)
    except FrontOfficeError as e:
        logger.warning(f"Reading names without the platform's ADP, which would not load: {e}")
        return {}
    average = {pid: kinds[kind] for pid, kinds in found.items() if kind in kinds}
    if average and today is not None and not log.signals(adp_key(league), today):
        log.keep(adp_key(league), today, {pid: [place] for pid, place in average.items()})
    return average


def adp_key(league: LeagueRules) -> str:
    """What a day's ADP is kept under: the season and the kind of league, which every league of that kind shares."""
    return f"adp:{league.season}:{adp_kind(league)}"


def adp_on(log: RankLog, league: LeagueRules, day: date | None, average: Mapping[str, float]) -> Mapping[str, float]:
    """The ADP kept on `day` (or within `perceived.LOOKBACK` before it); `average`, today's, where none was kept —
    drafts are over by the first week, so it has barely moved since."""
    kept = kept_on(log, adp_key(league), day) if day is not None else {}
    return {pid: signals[0] for pid, signals in kept.items() if signals} or average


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
    """One of the league's completed trades: each side as one team gave it, the week it went through — what the
    season's ranks are read up to (`through`) to price it as its managers saw it — the day, and the two teams."""

    sides: tuple[tuple[str, ...], tuple[str, ...]]
    week: int
    day: date | None = None
    teams: tuple[str, str] = ("", "")
    """The roster giving each side, by id."""


def completed(client: NFLSource, state: Week) -> list[Traded]:
    """The league's completed trades this season with a player on each side, oldest first; a week that will not
    load is left out. A trade of draft picks alone, or among three teams, prices no two sides against each other."""
    return trades(client, state.league.league_id, list(range(1, state.week + 1)))


def trades(client: NFLSource, league_id: str, weeks: list[int]) -> list[Traded]:
    """The trades `completed` reads, over `weeks` of any season's league."""
    batch = client.get_transactions_bulk(league_id, weeks)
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
                (first_got, first), (second_got, second) = got.items()
                # Each side is what one roster gave: what the other got.
                found.append(
                    Traded(
                        sides=(tuple(first), tuple(second)),
                        week=week,
                        day=datetime.fromtimestamp(move.when / 1000, UTC).astimezone(EASTERN).date()
                        if move.when
                        else None,
                        teams=(str(second_got), str(first_got)),
                    )
                )
    return found


@dataclass(frozen=True)
class Scored:
    """A season's game lines as the names read them: each player's points by week, and who played each week."""

    by_week: Mapping[int, Mapping[str, float]] = field(default_factory=dict)
    """Each player's points in the league's scoring in each week, by week."""

    clubs: Mapping[int, frozenset[str]] = field(default_factory=dict)
    """The clubs with a line in each week: a club missing had its bye, or the week would not load."""

    club_of: Mapping[str, str] = field(default_factory=dict)
    """Each player's club as his latest line had it."""

    took: Mapping[int, frozenset[str]] = field(default_factory=dict)
    """Who took the field each week (`evidence.took_the_field`): a line with no snaps is a game he sat out."""

    snaps: Mapping[int, Mapping[str, float]] = field(default_factory=dict)
    """Each player's share of his offense's snaps each week, where they were counted (`evidence.snap_share`)."""


def season_points(client: NFLSource, state: Week) -> Scored:
    """Each player's points in the league's scoring in each week played, by week; a week that will not load is
    left out."""
    played = weeks_played(state.week, state.is_regular_season)
    return points(client, state.league, played) if played else Scored()


def points(client: NFLSource, league: LeagueRules, weeks: list[int]) -> Scored:
    """Each player's points in `league`'s scoring in each of `weeks` of its season, by week, and the clubs each week
    saw play; a week that will not load is left out."""
    batch = client.get_nfl_game_lines(
        league.season, weeks, FANTASY_POSITIONS, league.scoring_format, league.scoring_rules
    )
    for week, error in batch.failures.items():
        logger.warning(f"Ranking seasons without week {week}, which would not load: {error}")
    club_of = {line.player_id: line.team for week in sorted(batch.values) for line in batch.values[week] if line.team}
    return Scored(
        by_week={
            week: {line.player_id: line.stats.get(league.scoring_format, 0.0) for line in lines}
            for week, lines in batch.values.items()
        },
        clubs={week: frozenset(line.team for line in lines if line.team) for week, lines in batch.values.items()},
        club_of=club_of,
        took={
            week: frozenset(line.player_id for line in lines if took_the_field(line))
            for week, lines in batch.values.items()
        },
        snaps={
            week: {line.player_id: share for line in lines if (share := snap_share(line)) is not None}
            for week, lines in batch.values.items()
        },
    )


def through(by_week: Mapping[int, Mapping[str, float]], before: int | None = None, since: int = 0) -> dict[str, float]:
    """Each player's points summed over the weeks played, or only those before `before` and from `since`."""
    total: dict[str, float] = defaultdict(float)
    for week, scored in by_week.items():
        if (before is None or week < before) and week >= since:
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


@dataclass(frozen=True)
class Season:
    """What a season's names are read from: the league's drafts, the platform's ADP and the points scored, each
    player's place at his position read as the overall place drafts take that place at (`slotted`)."""

    league: LeagueRules
    draft: Drafted
    average: Mapping[str, float]
    scored: Scored
    players: Mapping[str, PlayerInfo]
    years_back: int = 0
    """How many seasons before the catalog's this one is: what a player's age then is less by."""

    @property
    def by_week(self) -> Mapping[int, Mapping[str, float]]:
        return self.scored.by_week

    @property
    def positions(self) -> dict[str, str]:
        return {pid: meta.position for pid, meta in self.players.items()}

    def slot(self, scored: Mapping[str, float]) -> dict[str, float]:
        return slotted(scored, self.positions, self.average or self.draft.places)

    def season(self, before: int | None = None) -> dict[str, float]:
        """Each player's season up to `before`, slotted."""
        return self.slot(through(self.by_week, before))

    def dated(self, ids: Collection[str], week: int, average: Mapping[str, float]) -> dict[str, float]:
        """Each of `ids`' rank as the trade made in `week` saw it: the drafts, the ADP of its day and the season up to
        it, since nobody kept what was projected then."""
        return ranked(ids, self.draft.places, average, self.season(week))

    def history(
        self, client: NFLSource, made: Sequence[Traded], ranks: Sequence[Mapping[str, float]], log: RankLog
    ) -> list[PastTrade]:
        """Each trade made after the first week as it stood that day: both rosters as the week before it ended
        (`Matchup.players_points`), every player on them ranked on that day, and beside his name his form over the
        `FORM_WEEKS` before it, his age then and the weeks he was out — as ESPN's report kept that day said
        (`perceived.reported_on`), else the statuses kept that day (`OUT_KEY`), else inferred from the games he
        missed while his club played (`out_then`) — and both teams' needs that week (`needs_then`). ESPN keeps no
        past report: a day before the app began keeping it has no ESPN read."""
        weeks = sorted({trade.week - 1 for trade in made if trade.week > 1})
        if not weeks:
            return []
        batch = client.get_matchups_bulk(self.league.league_id, weeks)
        for week, error in batch.failures.items():
            logger.warning(f"Fitting without the trades after week {week}, whose rosters would not load: {error}")
        held = {
            week: {str(side.roster_id): tuple(side.players_points) for side in sides}
            for week, sides in batch.values.items()
        }
        end = season_end(self.league)
        found = []
        for trade, dated in zip(made, ranks, strict=True):
            on = held.get(trade.week - 1, {})
            rosters = (on.get(trade.teams[0], ()), on.get(trade.teams[1], ()))
            if not all(rosters):
                continue
            everyone = {*rosters[0], *rosters[1]}
            day = self.dated(everyone, trade.week, adp_on(log, self.league, trade.day, self.average))
            form = self.slot(through(self.by_week, trade.week, since=trade.week - FORM_WEEKS))
            said = kept_on(log, out_key(self.league), trade.day) if trade.day is not None else {}
            espn = reported_on(log, self.league.league_id, trade.day) if trade.day is not None else {}
            weeks_left = max(end - trade.week + 1, 0)
            found.append(
                PastTrade(
                    sides=trade.sides,
                    teams=trade.teams,
                    ranks=day | dict(dated),
                    factors={pid: self._factors(pid, form, trade, said, espn.get(pid), weeks_left) for pid in everyone},
                    rosters=rosters,
                    weeks_left=weeks_left,
                    needs=self.needs_then(trade, batch.values.get(trade.week - 1, [])),
                )
            )
        return found

    def _factors(
        self,
        pid: str,
        form: Mapping[str, float],
        trade: Traded,
        said: Mapping[str, Sequence[float]],
        espn: Reported | None,
        weeks_left: int,
    ) -> NameFactors:
        meta = self.players.get(pid)
        kept = said.get(pid)
        reported = weeks_out(espn, trade.day, OUT_WEEKS["OUT"]) if trade.day is not None else None
        if reported is not None:
            out, inferred = reported, False
        elif kept:
            out, inferred = kept[0], False
        else:
            out, inferred = self.out_then(pid, trade.week), True
        return NameFactors(
            name=surname(meta.name) if meta is not None else "",
            out_weeks=min(out, float(weeks_left)),
            inferred=inferred and out > 0,
            form_rank=form.get(pid),
            age=meta.age - self.years_back if meta is not None and meta.age else None,
        )

    def out_then(self, pid: str, week: int) -> float:
        """The weeks he was out going into `week`, inferred: the weeks just before it his club played and he did not
        (`played`), at most `MOST_INFERRED`, where he was a regular before them (`regular`). A week his club did not
        play (its bye, or a week that would not load) is passed over. A backup who sat — no snaps behind a starter —
        was never in the lineup to miss, and a player who took the field without scoring was healthy: both read as
        fit."""
        club = self.scored.club_of.get(pid) or (meta.team if (meta := self.players.get(pid)) else "")
        missed = 0
        for back in range(week - 1, 0, -1):
            if club not in self.scored.clubs.get(back, frozenset()):
                continue
            if self.played(pid, back):
                return float(min(missed, MOST_INFERRED)) if missed and self.regular(pid, back) else 0.0
            missed += 1
        return 0.0

    def played(self, pid: str, week: int) -> bool:
        """Whether he played `week`: took the field by its snaps (`Scored.took`), or scored where nobody counted them."""
        return pid in self.scored.took.get(week, frozenset()) or self.by_week.get(week, {}).get(pid, 0.0) > 0

    def regular(self, pid: str, week: int) -> bool:
        """Whether he was a regular as of `week`, a game he played: a `REGULAR` share of the snaps in one of his last
        `REGULAR_GAMES` games to it; where none of them had snaps counted (a kicker, a defense), points in one."""
        games = [back for back in range(week, 0, -1) if self.played(pid, back)][:REGULAR_GAMES]
        shares = [share for back in games if (share := self.scored.snaps.get(back, {}).get(pid)) is not None]
        if shares:
            return max(shares) >= REGULAR
        return any(self.by_week.get(back, {}).get(pid, 0.0) > 0 for back in games)

    def needs_then(self, trade: Traded, sides: Sequence[Matchup]) -> dict[str, frozenset[str]]:
        """Both teams' weakest positions as the week before the trade left them, read as the live needs are
        (`competitions.needs`): each lineup that week, its starters at their points a week up to then, summed by
        position against every team's."""
        played = max(trade.week - 1, 1)
        season = through(self.by_week, trade.week)
        figures: dict[str, dict[str, float]] = {}
        for side in sides:
            by_position: dict[str, float] = {}
            for pid in side.starters:
                if (meta := self.players.get(pid)) is not None and meta.position:
                    by_position[meta.position] = by_position.get(meta.position, 0.0) + season.get(pid, 0.0) / played
            figures[str(side.roster_id)] = by_position
        stands = shared_needs.standing(figures)
        return {team: frozenset(shared_needs.weak(stands[team])[:NEEDS]) for team in trade.teams if team in stands}


def perceived(
    client: NFLSource,
    state: Week,
    projections: Mapping[int, Mapping[str, Projection]],
    weeks: Sequence[int],
    *,
    log: RankLog = FORGETFUL,
    today: date | None = None,
) -> PerceivedMarket:
    """How the league's managers see every rostered or lately traded player (see the module), and the trades they
    have completed, each with the ranks of its own week: the drafts, the ADP kept on its day (`adp_on`) and the season
    up to it, since nobody kept what was projected then; `projections` are the platform's own for `weeks`, the weeks
    left. Today's ADP is kept in `log` where `today` is given."""
    league = state.league
    draft, average = drafted(client, league), adp(client, league, log, today)
    season = Season(league, draft, average, season_points(client, state), state.players)
    if today is not None:
        keep_statuses(log, league, state, today)
        rostered = {pid for team in state.rosters for pid in team.player_ids}
        keep_reports(
            log,
            league.league_id,
            today,
            {pid: report for pid, report in state.injuries.by_player.items() if pid in rostered},
        )
    ahead = season.slot(rest_of_season(projections, weeks))
    made = completed(client, state)
    ids = {pid for team in state.rosters for pid in team.player_ids}
    ids |= {pid for trade in made for side in trade.sides for pid in side}
    held = sum(len(team.player_ids) for team in state.rosters)
    dated = [
        season.dated({pid for side in trade.sides for pid in side}, trade.week, adp_on(log, league, trade.day, average))
        for trade in made
    ]
    return PerceivedMarket(
        ranks=ranked(ids, draft.places, average, season.season(), ahead),
        rostered=league.roster_spots * league.total_rosters or held,
        completed=tuple(trade.sides for trade in made),
        completed_ranks=tuple(dated),
        draft_prices=draft.prices,
        weeks_left=len(weeks),
        history=tuple(season.history(client, made, dated, log)),
    )


OUT_WEEKS = {status: 4.0 if status in LONG_TERM else 1.0 for status in RULED_OUT}
"""The weeks a ruling keeps a player out, as kept for a past day to read: a plain Out the coming game, a long one
(IR, PUP, a suspension) about a month."""


def out_key(league: LeagueRules) -> str:
    """What the statuses kept each day are filed under in the rank log: the season's, which every league shares."""
    return f"{OUT_KEY}:{league.season}"


def keep_statuses(log: RankLog, league: LeagueRules, state: Week, today: date) -> None:
    """Keep, once a day, who the platform rules out today and for how many weeks (`OUT_WEEKS`), each rostered player
    so ruled by id: what a trade made today reads of injuries once it is past."""
    if log.signals(out_key(league), today):
        return
    rostered = {pid for team in state.rosters for pid in team.player_ids}
    out = {
        pid: [OUT_WEEKS[status]]
        for pid in rostered
        if (meta := state.players.get(pid)) is not None and (status := meta.injury_status.upper()) in OUT_WEEKS
    }
    if out:
        log.keep(out_key(league), today, out)


def today(client: NFLSource, state: Week, *, log: RankLog = FORGETFUL, day: date | None = None) -> PerceivedMarket:
    """The league's perceived market read on its own, outside a trade search (`perceived`): the platform's
    projections for every week after this one to the league's last, a week that will not load left out; with the
    seasons the league renews (`earlier`)."""
    league = state.league
    weeks = list(range(state.week + 1, season_end(league) + 1))
    batch = client.get_projections_bulk(
        state.season, weeks, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
    )
    for week, error in batch.failures.items():
        logger.warning(f"Ranking the rest of seasons without week {week}'s projections, which would not load: {error}")
    found = perceived(client, state, batch.values, weeks, log=log, today=day)
    return replace(found, earlier=tuple(earlier(client, league, state.players)))


def earlier(client: NFLSource, league: LeagueRules, players: Mapping[str, PlayerInfo]) -> list[PerceivedMarket]:
    """Each season the league renews (`renews`), newest first, up to `SEASONS_BACK`, as its managers saw it: its
    completed trades, each priced on its own week (`past_season`). A season that will not load ends the chain."""
    found: list[PerceivedMarket] = []
    current, back = league, 0
    while current.renews and back < SEASONS_BACK:
        back += 1
        try:
            current = client.get_league(current.renews)
        except FrontOfficeError as e:
            logger.warning(f"Fitting without the seasons before {league.season}, which would not load: {e}")
            break
        if (season := past_season(client, current, players, back)) is not None:
            found.append(season)
    return found


def past_season(
    client: NFLSource, league: LeagueRules, players: Mapping[str, PlayerInfo], years_back: int
) -> PerceivedMarket | None:
    """A finished season's league as its managers saw it: its completed trades, each priced on the drafts, the
    season's ADP and the season up to its week, with both rosters that day for the weights' fit. None where it
    completed no trade."""
    weeks = list(range(1, season_end(league) + 1))
    made = trades(client, league.league_id, weeks)
    if not made:
        return None
    draft = drafted(client, league)
    season = Season(league, draft, adp(client, league), points(client, league, weeks), players, years_back)
    dated = [season.dated({pid for side in trade.sides for pid in side}, trade.week, season.average) for trade in made]
    return PerceivedMarket(
        ranks={},
        rostered=league.roster_spots * league.total_rosters,
        completed=tuple(trade.sides for trade in made),
        completed_ranks=tuple(dated),
        draft_prices=draft.prices,
        history=tuple(season.history(client, made, dated, FORGETFUL)),
    )
