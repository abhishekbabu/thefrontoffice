"""The playoff race in plain terms: for each team, what this week's results do to its place.

Generic. A provider hands over the table, the head-to-heads left and the places
(`Race`); this plays every way this week's head-to-heads can go, and for each
decides mathematically — over every way the weeks after it can still go, not a
simulation of them — whether each team has clinched a place or is out of it.
Those outcomes are then reduced to the fewest conditions that say them ("a win,
or a loss and Hoops losing"), and the season's simulation, where there is one,
says how often this week goes each way.

A place counts as clinched only when no team can finish level with it either;
one that holds only if a level record goes its way is said "on points" (the
league's own tiebreak), never guessed.

Every record is counted in half-results, so a tie is one and a win two, and the
question of whether a set of rivals can all reach a mark at once is a flow: each
head-to-head left hands out its results, either way, to the two teams in it.
"""

import itertools
import logging
from collections import Counter, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from thefrontoffice.application.season import SeasonEngine
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import (
    Fixture,
    PlayoffOdds,
    PlayoffRace,
    Race,
    RaceCondition,
    RaceResult,
    RaceScenario,
    RaceStatus,
    RaceTarget,
    RaceTeam,
    RaceWay,
    record,
)
from thefrontoffice.domain.ports import RaceProvider

logger = logging.getLogger(__name__)

MAX_ENUMERATED = 8
"""This week's head-to-heads whose every outcome is played: 256 ways, a sixteen-team league's week."""

Standing = Literal["in", "in_on_tiebreak", "out", "out_on_tiebreak", "open"]
"""One team's place after one outcome of this week: clinched, clinched unless a level record goes against it,
eliminated, eliminated unless a level record goes its way, or still to be decided."""

_CLINCHES: dict[RaceWay, tuple[Standing, Standing]] = {
    "clinches": ("in", "in_on_tiebreak"),
    "eliminated": ("out", "out_on_tiebreak"),
}

_INFINITE = 1 << 30


# ── the table in half-results ─────────────────────────────────────────────────


@dataclass(frozen=True)
class _Left:
    """The head-to-heads left after this week, and what each hands out, in units a flow can split."""

    fixtures: tuple[tuple[str, str], ...]
    units: int
    """What one head-to-head hands out between its two sides, in steps of `grain` half-results."""
    grain: int
    """Half-results a step is: one where a result can be shared (a tie), two where it goes whole to one side."""


def left_to_play(race: Race, fixtures: Iterable[Fixture]) -> _Left:
    """`fixtures` as the race plays them out: what each hands out, in steps a flow can split."""
    grain = 1 if race.draws else 2
    return _Left(
        fixtures=tuple((f.home, f.away) for f in fixtures),
        units=2 * race.per_fixture // grain,
        grain=grain,
    )


def _ceil(halves: int, grain: int) -> int:
    return -(-halves // grain)


def _floor(halves: int, grain: int) -> int:
    return halves // grain


def standing(values: Mapping[str, int], left: _Left, team: str, places: int) -> Standing:
    """Where `team` stands for a top-`places` finish with `values` banked (half-results) and `left` to play."""
    if places >= len(values):
        return "in"
    if places <= 0:
        return "out"
    if _clinched(values, left, team, places, level_threatens=True):
        return "in"
    if _eliminated(values, left, team, places, level_threatens=False):
        return "out"
    if _clinched(values, left, team, places, level_threatens=False):
        return "in_on_tiebreak"
    if _eliminated(values, left, team, places, level_threatens=True):
        return "out_on_tiebreak"
    return "open"


def _clinched(values: Mapping[str, int], left: _Left, team: str, places: int, *, level_threatens: bool) -> bool:
    """Whether `team`, losing every head-to-head left, still finishes top-`places`: no `places` rivals can all
    reach it at once (level with it, where `level_threatens`, or past it)."""
    mark = values[team]
    banked = dict(values)
    rest: list[tuple[str, str]] = []
    for home, away in left.fixtures:
        if team in (home, away):
            # Its losses are the other side's wins.
            banked[away if home == team else home] += left.units * left.grain
        else:
            rest.append((home, away))
    room = Counter[str]()
    for home, away in rest:
        room[home] += left.units
        room[away] += left.units
    need = {
        rival: _ceil(mark + (0 if level_threatens else 1) - banked[rival], left.grain)
        for rival in values
        if rival != team
    }
    reachable = [rival for rival, n in need.items() if n <= room[rival]]
    if len(reachable) < places:
        return True
    sure = [rival for rival in reachable if need[rival] <= 0]
    if len(sure) >= places:
        return False
    hopeful = sorted((r for r in reachable if need[r] > 0), key=lambda r: (need[r] - room[r], need[r]))
    for chosen in itertools.combinations(hopeful, places - len(sure)):
        if _all_reach({r: need[r] for r in chosen}, rest, left.units):
            return False
    return True


def _eliminated(values: Mapping[str, int], left: _Left, team: str, places: int, *, level_threatens: bool) -> bool:
    """Whether `team`, winning every head-to-head left, still finishes outside the top `places`: however the rest
    go, `places` rivals finish past it (or level with it, where `level_threatens`)."""
    mark = values[team] + sum(left.units * left.grain for home, away in left.fixtures if team in (home, away))
    rest = [(home, away) for home, away in left.fixtures if team not in (home, away)]
    cap = {
        rival: _floor(mark - (1 if level_threatens else 0) - values[rival], left.grain)
        for rival in values
        if rival != team
    }
    past = [rival for rival, c in cap.items() if c < 0]
    if len(past) >= places:
        return True
    room = Counter[str]()
    for home, away in rest:
        room[home] += left.units
        room[away] += left.units
    # The rivals free to finish past it: those most likely to, first.
    free = sorted((r for r in cap if cap[r] >= 0), key=lambda r: (cap[r] - room[r], cap[r]))
    for loose in itertools.combinations(free, min(places - 1 - len(past), len(free))):
        unbound = {*past, *loose}
        if _all_held({r: c for r, c in cap.items() if r not in unbound}, rest, left.units):
            return False
    return True


def _all_reach(need: Mapping[str, int], fixtures: Sequence[tuple[str, str]], units: int) -> bool:
    """Whether the head-to-heads can hand each team in `need` at least that many units at once."""
    total = sum(need.values())
    return _flow(fixtures, units, need) >= total


def _all_held(cap: Mapping[str, int], fixtures: Sequence[tuple[str, str]], units: int) -> bool:
    """Whether every head-to-head can be played out with no team in `cap` gaining more than its cap; a team not in it
    may gain any."""
    sink_cap = {team: cap.get(team, _INFINITE) for pair in fixtures for team in pair}
    return _flow(fixtures, units, sink_cap) >= units * len(fixtures)


def _flow(fixtures: Sequence[tuple[str, str]], units: int, sink: Mapping[str, int]) -> int:
    """The most units the head-to-heads can hand to the teams within each team's `sink` capacity (Edmonds-Karp)."""
    teams = sorted({team for pair in fixtures for team in pair} & set(sink))
    games = [pair for pair in fixtures if pair[0] in sink or pair[1] in sink]
    source, drain = 0, 1
    first_game = 2
    first_team = first_game + len(games)
    index = {team: first_team + i for i, team in enumerate(teams)}
    size = first_team + len(teams)
    capacity: list[dict[int, int]] = [{} for _ in range(size)]

    def edge(a: int, b: int, c: int) -> None:
        capacity[a][b] = capacity[a].get(b, 0) + c
        capacity[b].setdefault(a, 0)

    for i, (home, away) in enumerate(games):
        node = first_game + i
        edge(source, node, units)
        for side in (home, away):
            if side in index:
                edge(node, index[side], units)
    for team, node in index.items():
        edge(node, drain, max(0, sink[team]))
    total = 0
    while True:
        parent = {source: source}
        queue = deque([source])
        while queue and drain not in parent:
            at = queue.popleft()
            for nxt, c in capacity[at].items():
                if c > 0 and nxt not in parent:
                    parent[nxt] = at
                    queue.append(nxt)
        if drain not in parent:
            return total
        push = _INFINITE
        node = drain
        while node != source:
            push = min(push, capacity[parent[node]][node])
            node = parent[node]
        node = drain
        while node != source:
            capacity[parent[node]][node] -= push
            capacity[node][parent[node]] += push
            node = parent[node]
        total += push


# ── this week's outcomes ──────────────────────────────────────────────────────


def _targets(race: Race) -> list[tuple[RaceTarget, int]]:
    """The places raced for, each once: a bye only where there are byes, the first seed only where it is not the
    bye or the only place."""
    found: list[tuple[RaceTarget, int]] = [("playoffs", race.spots)]
    if 0 < race.byes < race.spots:
        found.append(("bye", race.byes))
    if race.spots > 1 and race.byes != 1:
        found.append(("first", 1))
    return found


def standings_by_outcome(race: Race) -> tuple[list[Fixture], dict[RaceTarget, dict[str, list[Standing]]]]:
    """This week's head-to-heads that are played out, and each team's standing for each place after each outcome
    of them, by outcome number: bit `i` set where the `i`th head-to-head's home side wins it.

    Where a head-to-head's result is not one win (each category counts), or the week has more than
    `MAX_ENUMERATED`, the week is left to play with the rest and only what holds whatever it brings is said.
    """
    this_week = [f for f in race.fixtures if f.week == race.week]
    after = [f for f in race.fixtures if f.week > race.week]
    played = this_week if race.per_fixture == 1 and len(this_week) <= MAX_ENUMERATED else []
    left = left_to_play(race, after if played else [*this_week, *after])
    base = {t.team_id: 2 * t.wins + t.ties for t in race.teams}
    found: dict[RaceTarget, dict[str, list[Standing]]] = {
        target: {t.team_id: [] for t in race.teams} for target, _ in _targets(race)
    }
    for outcome in range(1 << len(played)):
        values = dict(base)
        for i, fixture in enumerate(played):
            values[fixture.home if outcome >> i & 1 else fixture.away] += 2
        for target, places in _targets(race):
            for team in values:
                found[target][team].append(standing(values, left, team, places))
    return played, found


# ── the fewest conditions that say it ─────────────────────────────────────────

_Term = tuple[int, int]
"""A condition as (bits, mask): the outcomes whose bits under `mask` equal `bits`."""


def minimal_terms(ones: set[int], dont_care: set[int], variables: int) -> list[_Term]:
    """The fewest conditions covering every outcome in `ones`, each free to cover `dont_care` too (Quine-McCluskey,
    then the essential conditions and the widest of the rest)."""
    if not ones:
        return []
    full = (1 << variables) - 1
    current = {(m, full) for m in ones | dont_care}
    primes: set[_Term] = set()
    while current:
        merged: set[_Term] = set()
        used: set[_Term] = set()
        for a, b in itertools.combinations(sorted(current), 2):
            if a[1] != b[1]:
                continue
            diff = (a[0] ^ b[0]) & a[1]
            if diff and not diff & (diff - 1):
                merged.add((a[0] & ~diff & a[1], a[1] & ~diff))
                used.update((a, b))
        primes |= current - used
        current = merged
    primes = {(bits & mask, mask) for bits, mask in primes}

    def covers(term: _Term, outcome: int) -> bool:
        return outcome & term[1] == term[0]

    left = set(ones)
    chosen: list[_Term] = []
    while left:
        essential = [
            next(iter(covering))
            for outcome in sorted(left)
            if len(covering := [p for p in primes if covers(p, outcome)]) == 1
        ]
        pick = (
            essential[0]
            if essential
            else max(sorted(primes), key=lambda p: (sum(covers(p, o) for o in left), -p[1].bit_count()))
        )
        chosen.append(pick)
        left = {o for o in left if not covers(pick, o)}
    return sorted(set(chosen), key=lambda term: (term[1].bit_count(), term))


# ── the race ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Week:
    """This week as the conditions are said in it: its head-to-heads played out, and how often the simulation had
    each set of winners."""

    race: Race
    played: Sequence[Fixture]
    names: Mapping[str, str]
    values: Mapping[str, int]
    tally: Mapping[frozenset[str], int] | None

    @property
    def opponents(self) -> dict[str, str]:
        """Each side of this week's head-to-heads, to its opponent."""
        return {**{f.home: f.away for f in self.played}, **{f.away: f.home for f in self.played}}


def playoff_race(
    race: Race, odds: PlayoffOdds | None = None, tally: Mapping[frozenset[str], int] | None = None
) -> PlayoffRace:
    """Every team's race this week: each place it clinches or loses, on which of this week's results, in table order.

    `odds` and `tally` are the season's simulation, where one ran: each team's playoff chance, and how often each
    set of this week's winners came about, which each condition's chance is read from.
    """
    played, found = standings_by_outcome(race)
    values = {t.team_id: 2 * t.wins + t.ties for t in race.teams}
    week = _Week(race, played, {t.team_id: t.name for t in race.teams}, values, tally)
    chances = {t.team_id: t.playoffs for t in odds.teams} if odds is not None else {}
    teams: list[RaceTeam] = []
    for row in sorted(race.teams, key=lambda t: (-values[t.team_id], -t.points_for, t.name)):
        team = row.team_id
        scenarios = _kept(
            [
                scenario
                for target, _ in _targets(race)
                for way in _WAYS
                if (scenario := _scenario(week, team, target, way, found[target][team])) is not None
            ]
        )
        teams.append(
            RaceTeam(
                team_id=team,
                name=row.name,
                record=record(row.wins, row.losses, row.ties),
                mine=team == race.mine,
                line=line(scenarios, race.tiebreak, you=team == race.mine),
                live=any(not s.settled for s in scenarios),
                status=_status(scenarios),
                playoffs=chances.get(team),
                scenarios=scenarios,
            )
        )
    return PlayoffRace(
        week=race.week,
        spots=race.spots,
        byes=race.byes if 0 < race.byes < race.spots else 0,
        tiebreak=race.tiebreak,
        final=not any(f.week > race.week for f in race.fixtures),
        with_win=odds.with_win if odds is not None else None,
        with_loss=odds.with_loss if odds is not None else None,
        teams=teams,
    )


_WAYS: tuple[RaceWay, ...] = ("clinches", "eliminated")


def _scenario(
    week: _Week, team: str, target: RaceTarget, way: RaceWay, outcomes: Sequence[Standing]
) -> RaceScenario | None:
    """How `team` clinches or loses `target` this week, from its standing after each outcome; None where no outcome
    settles it."""
    sure, on_tiebreak = _CLINCHES[way]
    ones = {o for o, s in enumerate(outcomes) if s == sure}
    tied = {o for o, s in enumerate(outcomes) if s == on_tiebreak}
    if not ones and not tied:
        return None
    variables = len(week.played)
    conditions = [_condition(week, team, term, tiebreak=False) for term in minimal_terms(ones, set(), variables)]
    conditions += [
        _condition(week, team, term, tiebreak=True)
        for term in minimal_terms(tied, ones, variables)
        if any(o & term[1] == term[0] for o in tied)
    ]
    # Its own result first, then the fewest others: the way a manager reads it.
    conditions.sort(key=lambda c: (c.tiebreak, not (c.results and c.results[0].mine), len(c.results)))
    scenario = RaceScenario(
        target=target,
        way=way,
        conditions=conditions,
        chance=_chance(week, [c for c in conditions if not c.tiebreak]),
    )
    return scenario.model_copy(update={"said": said_as(scenario, week.race.tiebreak, you=team == week.race.mine)})


def _condition(week: _Week, team: str, term: _Term, *, tiebreak: bool) -> RaceCondition:
    bits, mask = term
    results: list[RaceResult] = []
    for i, fixture in enumerate(week.played):
        if not mask >> i & 1:
            continue
        winner = fixture.home if bits >> i & 1 else fixture.away
        if team in (fixture.home, fixture.away):
            named = team
        else:
            # The side named is the one higher in the table: the rival a manager watches.
            named = min((fixture.home, fixture.away), key=lambda side: (-week.values[side], week.names[side]))
        results.append(RaceResult(team_id=named, team=week.names[named], wins=winner == named, mine=named == team))
    results.sort(key=lambda r: not r.mine)
    condition = RaceCondition(results=results, tiebreak=tiebreak)
    return condition.model_copy(update={"chance": _chance(week, [condition])})


def _holds(condition: RaceCondition, winners: frozenset[str], opponents: Mapping[str, str]) -> bool:
    """Whether a week whose head-to-heads `winners` won meets `condition`: a side loses where its opponent won."""
    return all(
        (r.team_id in winners) if r.wins else (opponents.get(r.team_id, "") in winners) for r in condition.results
    )


def _chance(week: _Week, conditions: Sequence[RaceCondition]) -> float | None:
    """How often the simulation's weeks met any of `conditions`; None without one, or with nothing to meet."""
    total = sum(week.tally.values()) if week.tally else 0
    if not week.tally or not total or not conditions:
        return None
    opponents = week.opponents
    met = sum(count for winners, count in week.tally.items() if any(_holds(c, winners, opponents) for c in conditions))
    return met / total


def _status(scenarios: Sequence[RaceScenario]) -> RaceStatus:
    """Where a team's playoff place stands: settled either way, settled by this week's results, or neither."""
    playoffs = [s for s in scenarios if s.target == "playoffs"]
    for s in playoffs:
        if s.settled:
            return "clinched" if s.way == "clinches" else "eliminated"
    return "live" if playoffs else "open"


def _kept(scenarios: list[RaceScenario]) -> list[RaceScenario]:
    """Each place's scenarios, less what a settled one says already: out of the playoffs is out of a bye too, and
    out of a bye or the first seed for good is not worth a line while the playoff place is still to play for."""
    out = {s.target for s in scenarios if s.way == "eliminated" and s.settled}
    kept: list[RaceScenario] = []
    for s in scenarios:
        if "playoffs" in out and s.target != "playoffs":
            continue
        if s.way == "eliminated" and s.target != "playoffs" and s.settled:
            continue
        kept.append(s)
    return kept


# ── the line ──────────────────────────────────────────────────────────────────

_PLACE: dict[RaceTarget, str] = {"playoffs": "", "bye": " a bye", "first": " the 1 seed"}


def line(scenarios: Sequence[RaceScenario], tiebreak: str, *, you: bool = False) -> str:
    """The race in a line: the playoff place first, then a bye or the first seed once the place is safe. Only what
    settles it outright, where anything does; what hinges on the tiebreak is the scenarios' own."""
    by = {(s.target, s.way): s for s in scenarios}
    playoffs_in, playoffs_out = by.get(("playoffs", "clinches")), by.get(("playoffs", "eliminated"))
    if playoffs_out is not None and playoffs_out.settled:
        return "You can't make it" if you else "Can't make it"
    if playoffs_in is not None and playoffs_in.settled:
        for target in ("first", "bye"):
            got = by.get((target, "clinches"))
            if got is not None and got.settled:
                return f"{'You have' if you else 'Has'}{_PLACE[target]}"
        for target in ("bye", "first"):
            got = by.get((target, "clinches"))
            if got is not None:
                return f"In ·{_PLACE[target]} {_conditions(got, tiebreak, outright=True)}"
        return "You can't miss" if you else "Can't miss"
    said = [said_as(s, tiebreak, you=you, outright=True) for s in (playoffs_in, playoffs_out) if s is not None]
    if not said:
        return "Nothing settles it this week" if you else "Open"
    return "; ".join([said[0], *(part[0].lower() + part[1:] for part in said[1:])])


def said_as(scenario: RaceScenario, tiebreak: str, *, you: bool = False, outright: bool = False) -> str:
    """'Clinches a bye with a win, or a loss and Hoops losing'; `outright`, only the conditions that settle it
    without the tiebreak, where any do."""
    if scenario.way == "clinches":
        verb = f"{'You clinch' if you else 'Clinches'}{_PLACE[scenario.target]}"
    else:
        verb = "You're out" if you else "Out"
        if scenario.target != "playoffs":
            verb += f" of{_PLACE[scenario.target]}"
    return f"{verb} {_conditions(scenario, tiebreak, outright=outright)}"


def _conditions(scenario: RaceScenario, tiebreak: str, *, outright: bool) -> str:
    """'with a win, or a loss and Hoops losing'."""
    sure = [c for c in scenario.conditions if not c.tiebreak]
    shown = sure if outright and sure else scenario.conditions
    if any(not c.results and not c.tiebreak for c in shown):
        return "whatever happens"
    terms = [_term(c, tiebreak) for c in shown]
    joined = terms[0] if len(terms) == 1 else ", ".join(terms[:-1]) + ", or " + terms[-1]
    return joined if joined.startswith("on ") else f"with {joined}"


def _term(condition: RaceCondition, tiebreak: str) -> str:
    """'a loss and Hoops losing', '(on points)' after one that holds only on the tiebreak."""
    parts = [
        ("a win" if r.wins else "a loss") if r.mine else f"{r.team} {'winning' if r.wins else 'losing'}"
        for r in condition.results
    ]
    if not parts:
        return f"on {tiebreak}"
    said = " and ".join(parts)
    return f"{said} (on {tiebreak})" if condition.tiebreak else said


# ── the engine ────────────────────────────────────────────────────────────────


class RaceEngine:
    """A provider's playoff race, settled for this week, with the season's simulation's chances where it has one."""

    def __init__(self, provider: RaceProvider, *, season: SeasonEngine | None = None):
        self.provider = provider
        self.season = season

    def race(self, league_id: str) -> PlayoffRace | None:
        """Every team's race this week; None where the regular season is over or has no playoffs."""
        race = self.provider.race(league_id)
        if race is None or not race.spots:
            return None
        tally = Counter[frozenset[str]]()
        odds = None
        if self.season is not None:
            try:
                odds = self.season.odds(league_id, tally=tally)
            except FrontOfficeError as e:
                logger.warning(f"Saying the race without its chances: {e}")
        return playoff_race(race, odds, tally)

    def yours(self, league_id: str) -> str:
        """Your race in a line where this week's results can settle it; empty where they cannot, or there is none.
        No simulation: what an inbox across leagues reads."""
        race = self.provider.race(league_id)
        if race is None or not race.spots:
            return ""
        mine = next((team for team in playoff_race(race).teams if team.mine), None)
        return mine.line if mine is not None and mine.live else ""
