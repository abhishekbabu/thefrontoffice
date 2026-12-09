"""The basketball trades worth offering: one or two of yours for one of theirs, near even in worth, that your
weeks come out ahead on and theirs do too.

What a trade does is measured in the league's own terms, week by week, from
each roster's daily lineups (`strength.py`): a points league's fantasy points a
week, or a category league's categories you expect to take — against the team
you actually play each regular-season week, and against the field in a playoff
week, whose opponent is not drawn yet. The other side is measured the same way
over every week left, which is the case for him saying yes.

A trade lands after the league's review, so it changes the weeks after this
one. The season engine plays those out for the playoff race; a category week
has no one score to draw, so its fixtures carry each side's chance of taking
it (`Fixture.chances`), and a trade replaces the chances of every fixture
either team plays.

What a trade costs in worth is a player's game in the league's scoring over the
best free agent's, times the games his club has left (`competitions.trades.offers`
prices the offers). Players on an injured slot neither move nor are moved for:
their slot would not follow them. They still play for their own side from the
day ESPN expects them back. A two-for-one leaves the other side a player over
its roster where it is full, so it drops its least valuable one, which its weeks
are measured without; the spot it frees on yours is named with the free agent
who would help most in it, and not counted in the trade's worth — a drop could
open it anyway.
"""

import logging
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from thefrontoffice.adapters.outbound.competitions.nba.lineup import started
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.news import TRADE_TALK
from thefrontoffice.adapters.outbound.competitions.nba.rules import INJURED_SLOTS, ruled_out
from thefrontoffice.adapters.outbound.competitions.nba.strength import (
    FITTED,
    POINTS,
    Profile,
    Scored,
    Totals,
    Uncertainty,
    category_chances,
    loadings,
    points_spread,
    week_chances,
    week_totals,
)
from thefrontoffice.adapters.outbound.competitions.trades import counters, offers
from thefrontoffice.domain.errors import PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import (
    CategoryFit,
    Fixture,
    Offer,
    PerceivedMarket,
    SeasonInput,
    Stat,
    TeamRecord,
    TeamWeek,
    TradeMarket,
    TradeMeasure,
    TradeOption,
    by_names,
    standing,
)

logger = logging.getLogger(__name__)

THEIR_GAIN: dict[TradeMeasure, float] = {"points": 10.0, "categories": 0.1}
"""What a week the other side must gain to say yes: a tenth of a regular's week in points, or a category every
ten weeks — small beside a week, and still more than a trade's rounding."""

TOTAL_GAIN: dict[TradeMeasure, float] = {"points": 50.0, "categories": 0.5}
"""What a trade must add for you over the rest of the season: half a regular's week in points, or half a
category — less is a trade not worth the asking."""

STRENGTH_ERROR = 0.04
"""How far a team's real strength may sit off its means, as a share of a typical week's points: a rotation
change or a slump that lasts, not a night's swing."""

CHANCE_ERROR = 0.5
"""How far a team's real strength may sit off its category chances now, in standard deviations of a week's margin
(`SeasonInput.chance_error`). Measured on a ten-team league's first six weeks: every pair of teams forecast from
the rosters at each week's start for that week and the weeks after, against who would have won had they met. The
part of a team's miss shared across two different weeks, the part that persists, came to 0.52 (0.19-0.74)."""

CHANCE_DRIFT = 0.3
"""How much further it may wander each week ahead (`SeasonInput.chance_drift`): from the same backtest, that
shared miss growing with how far ahead the earlier of the two weeks lay, 0.28 a week's square root (0-0.44)."""

PICKUPS_TRIED = 5
"""The best free agents tried in the spot a two-for-one frees: past them, none is a pickup worth naming."""


@dataclass(frozen=True)
class Week:
    """One matchup week, as a roster's lineups play it."""

    week: int
    days: Mapping[str, frozenset[date]]
    """The nights each player can play, by Yahoo key: his club's, from his return while he is ruled out — for the
    week being played, only those still to come."""

    pairs: Sequence[tuple[str, str]] = ()
    """Its matchups by team key; none for a playoff week not drawn yet."""


@dataclass(frozen=True)
class League:
    """Everything a basketball trade is measured against."""

    mine: str
    teams: Sequence[TeamRecord]
    rosters: Mapping[str, Sequence[Player]]
    profiles: Mapping[str, Profile]
    """What a game of each player gives, rostered or free, by key."""
    weeks: Sequence[Week]
    """The week being played, then every week to the end of the playoffs."""
    playoff_start: int
    spots: int
    slots: int
    """Lineup slots that score each night."""
    lineup: tuple[str, ...] = ()
    """Those slots, one per place, as the settings name them (`lineup.slots`): a night seats only who they take.
    None where the settings list none, and the first `slots` who play start."""
    roster_size: int = 0
    """Players a team may hold outside its injured slots; nought for no limit known."""
    categories: Sequence[Scored] = ()
    """What a week is won on; none in a points league."""
    banked: Mapping[str, Totals] = field(default_factory=dict)
    """What each team has scored this week so far, by key."""
    wire: Sequence[Player] = ()
    weekly: bool = False
    deadline: date | None = None
    seed: int = 0
    uncertainty: Uncertainty = FITTED
    """How far a week may stray from what its games add up to (`strength.FITTED`)."""
    untouchable: frozenset[str] = frozenset()
    """Your players the manager marked untouchable, by key: never given away."""
    form: Mapping[str, Stat] = field(default_factory=dict)
    """Each player's pricing line, by key, where something beyond his blend prices him (`views.priced`)."""
    talk: Mapping[str, str] = field(default_factory=dict)
    """Each player his news puts in trade talk, by key: the story (`news.talked`). One you would receive is said on
    the idea; one you would give is fine to move."""
    punted: frozenset[str] = frozenset()
    """The categories your build gives up, by label: your weeks count the rest. Theirs count every one."""
    perceived: PerceivedMarket | None = None
    """How the league's managers see its players (`PerceivedMarket`): a player shopped is never offered for a
    name they would not give him for. None where the platform's figures did not load."""

    @property
    def measure(self) -> TradeMeasure:
        return "categories" if self.categories else "points"


def build(league: League) -> TradeMarket | None:
    """The rest of the season, and every trade near even in worth that improves your weeks; None once the
    regular season is over."""
    if not _open(league):
        return None
    model = _Model(league)
    regular, playoffs = _after(league)
    options: list[TradeOption] = []
    for team in league.rosters:
        if team != league.mine:
            options += _Search(model, team, regular, playoffs).options()
    logger.info(f"Found {len(options)} basketball trades near even in worth that help your weeks")
    return _market(model, options, regular, playoffs)


def odds(league: League) -> list[float]:
    """Your chance of taking each category a regular-season week left, in `League.categories` order, on average
    over those weeks — the week being played where it is the last; none once the regular season is over."""
    if not _open(league) or not league.categories:
        return []
    model = _Model(league)
    regular, _ = _after(league)
    return model.taken(league.mine, model.base, regular or [league.weeks[0]])


def offer(league: League, offered: Offer) -> TradeMarket | None:
    """The rest of the season, with the trade `offered` priced as its only option; None once the regular season
    is over.

    Raises:
        TeamNotFoundError: no other team in the league has the offer's team id.
        PlayerNotFoundError: a player is not on the roster the offer names him on.
    """
    if not _open(league):
        return None
    partner = _checked(league, offered)
    model = _Model(league)
    regular, playoffs = _after(league)
    option = _Search(model, partner, regular, playoffs).priced(offered.giving_ids, offered.receiving_ids)
    return _market(model, [option], regular, playoffs)


COUNTERS_KEPT = 12
"""The counters handed on to be played out against the season, the best for you first: each costs a simulation."""


def counter(league: League, offered: Offer) -> TradeMarket | None:
    """The rest of the season, with the counters to `offered` both sides gain on as its options (`trades.counters`),
    none giving an untouchable, each saying how it moves the other side's categories; None once the regular season
    is over.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: as `offer` raises them.
    """
    if not _open(league):
        return None
    partner = _checked(league, offered)
    model = _Model(league)
    regular, playoffs = _after(league)
    search = _Search(model, partner, regular, playoffs)
    moves = counters(
        offered.giving_ids,
        offered.receiving_ids,
        search.tradeable(league.mine),
        search.tradeable(partner),
        league.untouchable,
    )
    found = []
    for give, get in moves:
        option = search.priced(give, get, margins=True)
        gain = option.points * len(regular) + (option.playoff_points or 0.0) * len(playoffs)
        if gain > 0 and option.their_points >= THEIR_GAIN[league.measure]:
            found.append(option)
    found.sort(key=lambda option: -(option.playoff_points or option.points))
    logger.info(f"Found {len(found)} counters both sides gain on of {len(moves)} tried")
    return _market(model, found[:COUNTERS_KEPT], regular, playoffs)


SHOPPED_KEPT = 12
"""The trades giving a shopped player handed on to be played out against the season, the best for you first."""


def shop(league: League, player_id: str, team_id: str | None = None) -> TradeMarket | None:
    """The rest of the season, with the trades giving `player_id` that both sides gain on as its options — with
    every other team, or `team_id` alone — each saying how it moves both sides' categories; None once the regular
    season is over.

    Raises:
        TeamNotFoundError: `team_id` names no other team in the league.
        PlayerNotFoundError: `player_id` is not on your roster, or sits on an injured slot.
    """
    if not _open(league):
        return None
    if team_id is not None and (team_id == league.mine or team_id not in league.rosters):
        raise TeamNotFoundError(team_id=team_id)
    model = _Model(league)
    if player_id in model.injured or all(p.player_key != player_id for p in league.rosters[league.mine]):
        raise PlayerNotFoundError([player_id])
    regular, playoffs = _after(league)
    partners = [team_id] if team_id is not None else [team for team in league.rosters if team != league.mine]
    searches = {team: _Search(model, team, regular, playoffs) for team in partners}
    found = [option for search in searches.values() for option in search.options(shopping=player_id)]
    found.sort(key=lambda option: -(option.playoff_points or option.points))
    kept = [
        searches[option.team_id].priced(option.giving_ids, option.receiving_ids, margins=True)
        for option in found[:SHOPPED_KEPT]
    ]
    logger.info(f"Found {len(found)} trades giving {player_id} that both sides gain on")
    return _market(model, kept, regular, playoffs)


def _checked(league: League, offered: Offer) -> str:
    """The offer's partner, once both sides are where it says.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: as `offer` raises them.
    """
    partner = offered.team_id
    if partner == league.mine or partner not in league.rosters:
        raise TeamNotFoundError(team_id=partner)
    held = {team: {p.player_key for p in players} for team, players in league.rosters.items()}
    missing = [pid for pid in offered.giving_ids if pid not in held[league.mine]]
    missing += [pid for pid in offered.receiving_ids if pid not in held[partner]]
    if missing:
        raise PlayerNotFoundError(missing)
    return partner


def _open(league: League) -> bool:
    """Whether a trade made now still has regular-season weeks to change."""
    current = league.weeks[0].week if league.weeks else 0
    return bool(current) and current < league.playoff_start and league.mine in league.rosters


def _after(league: League) -> tuple[list[Week], list[Week]]:
    """The weeks a trade made now changes: the regular season's after this one, and the playoffs'."""
    current = league.weeks[0].week
    after = [w for w in league.weeks if w.week > current]
    return [w for w in after if w.week < league.playoff_start], [w for w in after if w.week >= league.playoff_start]


def _market(
    model: _Model, options: Sequence[TradeOption], regular: Sequence[Week], playoffs: Sequence[Week]
) -> TradeMarket:
    league = model.league
    return TradeMarket(
        season=_season(model),
        options=tuple(options),
        regular_weeks=len(regular),
        playoff_weeks=len(playoffs),
        measure=league.measure,
        deadline=league.deadline,
        least_their_gain=THEIR_GAIN[league.measure],
        least_total_gain=TOTAL_GAIN[league.measure],
        perceived=league.perceived,
    )


Lineup = tuple[str, ...]
"""A roster's players best first, which is the order its nights are filled in."""


class _Model:
    """The league's weeks, with every roster's totals and every pairing's chances kept as they are worked out:
    the search asks the same lineup again and again."""

    def __init__(self, league: League) -> None:
        self.league = league
        self.value = {key: found.value for key, found in league.profiles.items()}
        self.players = {p.player_key: p for players in [*league.rosters.values(), league.wire] for p in players}
        self.injured = {p.player_key for players in league.rosters.values() for p in players if p.slot in INJURED_SLOTS}
        self.positions = {key: player.position for key, player in self.players.items()}
        self.base = {team: self.lineup(p.player_key for p in players) for team, players in league.rosters.items()}
        self.opponents = {
            w.week: {team: other for home, away in w.pairs for team, other in ((home, away), (away, home))}
            for w in league.weeks
        }
        self.every = tuple(True for _ in league.categories)
        self.kept = tuple(category.label not in league.punted for category in league.categories)
        """Which categories count toward a week: every one for any team, those your build keeps for yours."""
        self.together = loadings(league.categories, league.uncertainty)
        """How each category's margin moves with the swing a week's categories share (`strength.week_chances`)."""
        self._totals: dict[tuple[Lineup, int], Totals] = {}
        self._expected: dict[tuple[Lineup, Lineup, int], list[float]] = {}

    def lineup(self, keys: Iterable[str]) -> Lineup:
        """Players best first, ties broken by key so the same roster is always the same lineup."""
        return tuple(sorted(set(keys), key=lambda key: (-self.value.get(key, 0.0), key)))

    def totals(self, lineup: Lineup, week: Week) -> Totals:
        if (lineup, week.week) not in self._totals:
            counts = started(
                lineup,
                week.days,
                self.league.slots,
                weekly=self.league.weekly,
                lineup=self.league.lineup,
                positions=self.positions,
            )
            self._totals[lineup, week.week] = week_totals(counts, self.league.profiles, self.league.uncertainty)
        return self._totals[lineup, week.week]

    def chances(self, mine: Lineup, theirs: Lineup, week: Week) -> list[float]:
        """Your chance of taking each category from them that week."""
        key = (mine, theirs, week.week)
        if key not in self._expected:
            self._expected[key] = category_chances(
                self.totals(mine, week), self.totals(theirs, week), self.league.categories
            )
        return self._expected[key]

    def worth(self, team: str, rosters: Mapping[str, Lineup], week: Week) -> float:
        """A team's week in the league's measure: its fantasy points, or the categories it expects to take from
        the team it plays — from each of the others in turn where nobody is drawn yet. Yours counts only the
        categories your build keeps (`League.punted`)."""
        mine = rosters[team]
        if not self.league.categories:
            return self.totals(mine, week).mean.get(POINTS, 0.0)
        opponent = self.opponents[week.week].get(team)
        faced = [opponent] if opponent else [other for other in rosters if other != team]
        counted = self.kept if team == self.league.mine else self.every
        return (
            statistics.fmean(
                sum(
                    chance
                    for chance, kept in zip(self.chances(mine, rosters[other], week), counted, strict=True)
                    if kept
                )
                for other in faced
            )
            if faced
            else 0.0
        )

    def per_week(self, team: str, rosters: Mapping[str, Lineup], weeks: Sequence[Week]) -> float:
        return statistics.fmean(self.worth(team, rosters, w) for w in weeks) if weeks else 0.0

    def taken(self, team: str, rosters: Mapping[str, Lineup], weeks: Sequence[Week]) -> list[float]:
        """A team's chance of taking each category a week, on average over `weeks`: against the team it plays, or
        each of the others in turn where nobody is drawn yet."""
        by_week = []
        for week in weeks:
            opponent = self.opponents[week.week].get(team)
            faced = [opponent] if opponent else [other for other in rosters if other != team]
            by_week += [self.chances(rosters[team], rosters[other], week) for other in faced]
        return [statistics.fmean(column) for column in zip(*by_week, strict=True)] if by_week else []

    def fixture(self, home: str, away: str, rosters: Mapping[str, Lineup], week: Week) -> Fixture:
        """A category week between two rosters, as each side's chance of taking it."""
        chances = week_chances(self.chances(rosters[home], rosters[away], week), self.together)
        return Fixture(week.week, home, away, chances=chances)

    def scored(self, team: str, lineup: Lineup, week: Week) -> TeamWeek:
        """A points week of a roster as the season draws it."""
        totals = self.totals(lineup, week)
        return TeamWeek(team, week.week, totals.mean.get(POINTS, 0.0), points_spread(totals))


def season(league: League) -> SeasonInput:
    """The regular season left, ready to simulate: what the trades are priced against, with none to price."""
    return _season(_Model(league))


def _season(model: _Model) -> SeasonInput:
    """The regular season left, the week being played with what each side has banked in it."""
    league = model.league
    current = league.weeks[0]
    regular = [w for w in league.weeks if w.week < league.playoff_start]
    rosters = model.base
    scoring: list[TeamWeek] = []
    fixtures: list[Fixture] = []
    for week in regular:
        banked = league.banked if week is current else {}
        if league.categories:
            for home, away in week.pairs:
                mine, theirs = (model.totals(rosters[team], week).plus(_banked(banked, team)) for team in (home, away))
                chances = week_chances(category_chances(mine, theirs, league.categories), model.together)
                fixtures.append(Fixture(week.week, home, away, chances=chances))
            continue
        fixtures += [Fixture(week.week, home, away) for home, away in week.pairs]
        for team, lineup in rosters.items():
            row = model.scored(team, lineup, week)
            so_far = _banked(banked, team).mean.get(POINTS, 0.0)
            scoring.append(TeamWeek(team, week.week, row.mean + so_far, row.spread))
    means = [row.mean for row in scoring if row.week != current.week]
    return SeasonInput(
        teams=tuple(league.teams),
        fixtures=tuple(fixtures),
        scoring=tuple(scoring),
        spots=league.spots,
        mine=league.mine,
        week=current.week,
        strength_error=STRENGTH_ERROR * statistics.median(means) if means else 0.0,
        chance_error=CHANCE_ERROR if league.categories else 0.0,
        chance_drift=CHANCE_DRIFT if league.categories else 0.0,
        seed=league.seed,
    )


def _banked(banked: Mapping[str, Totals], team: str) -> Totals:
    return banked.get(team, Totals())


class _Search:
    """Every trade with one team that improves your weeks and is near even in worth."""

    def __init__(self, model: _Model, partner: str, regular: Sequence[Week], playoffs: Sequence[Week]) -> None:
        self.model = model
        self.league = model.league
        self.partner = partner
        self.regular, self.playoffs = regular, playoffs
        self.every = [*regular, *playoffs]
        self.games = {key: sum(len(w.days.get(key, ())) for w in self.every) for key in self.league.profiles}
        self.replacement = max(
            (
                model.value.get(p.player_key, 0.0)
                for p in self.league.wire
                if p.player_key in self.league.profiles and not ruled_out(p.status)
            ),
            default=0.0,
        )

    def worth(self, key: str) -> float:
        """What he is worth to anyone: his game over the best free agent's, times the games he has left."""
        return max(0.0, self.model.value.get(key, 0.0) - self.replacement) * self.games.get(key, 0)

    def options(self, shopping: str | None = None) -> list[TradeOption]:
        """Every trade near even in worth that both sides' weeks come out ahead on; with `shopping`, only those
        giving that player of yours that their weeks lose nothing on, and whose names they might take
        (`acceptance.by_names`): a player shopped is pitched to them, not found for them."""
        mine, base = self.league.mine, self.model.base
        least = THEIR_GAIN[self.league.measure] if shopping is None else -THEIR_GAIN[self.league.measure]
        my_ids = [key for key in self._tradeable(mine) if key not in self.league.untouchable]
        their_ids = self._tradeable(self.partner)

        # Losing a player never helps a lineup, so a trade can only help you if
        # what you get improves it on its own; that alone prunes most of theirs.
        wanted = [pid for pid in their_ids if self._total(self._gain({**base, mine: self._with(mine, add=[pid])})) > 0]
        found = []
        for get in wanted:
            for give in offers(my_ids, self.worth, self.worth(get)):
                if shopping is not None and shopping not in give:
                    continue
                if shopping is not None and by_names(self.league.perceived, [get], give, self.partner) == "long_shot":
                    continue
                rosters = self._after(give, [get])
                gain = self._gain(rosters)
                if self._total(gain) <= 0:
                    continue
                # Both sides must come out ahead: a manager out of the race still says no to a worse team.
                theirs = self._theirs(rosters)
                if theirs <= least if shopping is not None else theirs < least:
                    continue
                found.append(self._option(rosters, give, [get], gain, theirs))
        return sorted(found, key=lambda option: -(option.playoff_points or option.points))

    def priced(self, give: Sequence[str], get: Sequence[str], *, margins: bool = False) -> TradeOption:
        """One trade as it stands, whatever it does to either side: an offer is priced, not searched for.

        With `margins`, also how it moves the other side's chance of each category over every week left: what a
        counter is pitched on.
        """
        rosters = self._after(give, get)
        option = self._option(rosters, give, get, self._gain(rosters), self._theirs(rosters))
        if not self.league.categories:
            return option
        mine, base, labels = self.league.mine, self.model.base, [c.label for c in self.league.categories]
        before, after = (self.model.taken(mine, lineups, self.regular) for lineups in (base, rosters))
        fit = tuple(
            CategoryFit(name=label, before=was, standing=standing(was), change=now - was)
            for label, was, now in zip(labels, before, after, strict=True)
        )
        if not margins:
            return replace(option, fit=fit)
        was, now = (self.model.taken(self.partner, lineups, self.every) for lineups in (base, rosters))
        moved = tuple((label, b - a) for label, a, b in zip(labels, was, now, strict=True))
        return replace(option, fit=fit, their_margins=moved)

    def tradeable(self, team: str) -> list[str]:
        """Who could move from `team`: not those on an injured slot."""
        return self._tradeable(team)

    def _after(self, give: Sequence[str], get: Sequence[str]) -> dict[str, Lineup]:
        """Every roster once the trade is made, each side within its limit."""
        mine, partner = self.league.mine, self.partner
        return {
            **self.model.base,
            mine: self._fitted(self._with(mine, add=get, drop=give), get),
            partner: self._fitted(self._with(partner, add=give, drop=get), give),
        }

    def _gain(self, rosters: Mapping[str, Lineup]) -> tuple[float, float]:
        """What your weeks gain: a regular-season week's, and a playoff week's."""
        model, mine, base = self.model, self.league.mine, self.model.base
        regular = model.per_week(mine, rosters, self.regular) - model.per_week(mine, base, self.regular)
        playoffs = model.per_week(mine, rosters, self.playoffs) - model.per_week(mine, base, self.playoffs)
        return regular, playoffs

    def _total(self, gain: tuple[float, float]) -> float:
        return gain[0] * len(self.regular) + gain[1] * len(self.playoffs)

    def _theirs(self, rosters: Mapping[str, Lineup]) -> float:
        """What the other side's weeks gain, across every week left."""
        model, partner = self.model, self.partner
        return model.per_week(partner, rosters, self.every) - model.per_week(partner, model.base, self.every)

    def _option(
        self,
        rosters: Mapping[str, Lineup],
        give: Sequence[str],
        get: Sequence[str],
        gain: tuple[float, float],
        theirs: float,
    ) -> TradeOption:
        model, mine, partner = self.model, self.league.mine, self.partner
        changed = (mine, partner)
        return TradeOption(
            team_id=partner,
            giving=tuple(self._label(pid) for pid in give),
            receiving=tuple(self._label(pid) for pid in get),
            giving_ids=tuple(give),
            receiving_ids=tuple(get),
            points=gain[0],
            their_points=theirs,
            playoff_points=gain[1] if self.playoffs else None,
            pickup=self._pickup(rosters) if len(give) > len(get) else "",
            form=self._form([*give, *get], get),
            scoring=()
            if self.league.categories
            else tuple(model.scored(team, rosters[team], week) for team in changed for week in self.regular),
            fixtures=tuple(
                model.fixture(home, away, rosters, week)
                for week in self.regular
                for home, away in week.pairs
                if home in changed or away in changed
            )
            if self.league.categories
            else (),
        )

    def _tradeable(self, team: str) -> list[str]:
        """Players who could move: not those on an injured slot, whose slot would not follow them."""
        return [p.player_key for p in self.league.rosters[team] if p.player_key not in self.model.injured]

    def _with(self, team: str, add: Iterable[str] = (), drop: Iterable[str] = ()) -> Lineup:
        dropped = set(drop)
        return self.model.lineup([*(key for key in self.model.base[team] if key not in dropped), *add])

    def _fitted(self, lineup: Lineup, arriving: Sequence[str]) -> Lineup:
        """A roster within its limit: over it, less its least valuable player outside an injured slot who is not
        one just arriving — the drop Yahoo asks of a team taking two for one."""
        held = [key for key in lineup if key not in self.model.injured]
        size = self.league.roster_size
        if not size or len(held) <= size:
            return lineup
        cut = [key for key in reversed(held) if key not in arriving][: len(held) - size]
        return tuple(key for key in lineup if key not in cut)

    def _pickup(self, rosters: Mapping[str, Lineup]) -> str:
        """The free agent who would help your weeks most in the spot a two-for-one frees, where one would."""
        mine = self.league.mine
        rostered = {key for lineup in self.model.base.values() for key in lineup}
        candidates = sorted(
            (
                p
                for p in self.league.wire
                if p.player_key in self.league.profiles and p.player_key not in rostered and not ruled_out(p.status)
            ),
            key=lambda p: -self.model.value.get(p.player_key, 0.0),
        )[:PICKUPS_TRIED]
        now = self.model.per_week(mine, rosters, self.every)
        best, gain = "", 0.0
        for player in candidates:
            added = {**rosters, mine: self.model.lineup([*rosters[mine], player.player_key])}
            more = self.model.per_week(mine, added, self.every) - now
            if more > gain:
                best, gain = self._label(player.player_key), more
        return best

    def _form(self, keys: Sequence[str], received: Sequence[str]) -> tuple[Stat, ...]:
        """The pricing lines for the players a trade moves (`League.form`), the one received in trade talk with his
        story: you would take on a role that may move again."""
        lines = []
        for key in keys:
            found = self.league.form.get(key)
            story = self.league.talk.get(key) if key in received else None
            if story:
                talk = f"{TRADE_TALK}: {story}"
                name = self.model.players[key].name
                found = Stat(label=name, value=f"{found.value} · {talk}" if found else talk)
            if found is not None:
                lines.append(found)
        return tuple(lines)

    def _label(self, key: str) -> str:
        player = self.model.players[key]
        return f"{player.name} ({player.position})" if player.position else player.name
