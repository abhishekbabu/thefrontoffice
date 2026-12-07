"""A basketball week, as the matchup page reads it: each side, and the score.

A category league is scored category by category. Yahoo's scoreboard carries
each side's totals by stat id, as it prints them; these read them into the
shared shapes. Who leads a category is worked out here rather than taken from
Yahoo's own winners, so a week still being played reads the same way as one
that has finished.

A points league is scored in fantasy points, which Yahoo totals for each side
and projects to the week's end; the categories behind them win nothing.

The real games inside the week, and how many each club has left, are read from
Sleeper's schedule (`SleeperNBASchedule`), since Yahoo publishes none.
"""

import logging
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal, Protocol

from thefrontoffice.adapters.outbound.competitions import schedule_grid
from thefrontoffice.adapters.outbound.competitions.dates import parse_day, span, weekday_day_month
from thefrontoffice.adapters.outbound.competitions.nba import lineup, views
from thefrontoffice.adapters.outbound.competitions.nba.clubs import espn_club
from thefrontoffice.adapters.outbound.competitions.nba.league import ended
from thefrontoffice.adapters.outbound.competitions.nba.model import (
    UNSTARTED_SLOTS,
    HeadToHead,
    LeagueCategory,
    Player,
    WeekSide,
)
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    INJURED_SLOTS,
    PACIFIC,
    POSITIONS,
    fits,
    ruled_out,
    stranded,
)
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading
from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperNBASource
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.domain.models import (
    Action,
    CategoryLine,
    GridPeriod,
    LineupDay,
    Match,
    PlayerRef,
    PositionGroup,
    ScheduleGrid,
    Side,
    Spot,
    Stat,
    Summary,
    Tone,
    WeekRange,
    WeekResult,
)

logger = logging.getLogger(__name__)

BENCH = "BN"
"""Yahoo's slot for a player on the roster but not in the day's lineup."""


def categories(
    scored: Sequence[LeagueCategory], mine: Mapping[str, str], theirs: Mapping[str, str]
) -> list[CategoryLine]:
    """One line per category the league scores, in its settings' order, each side's figure by stat id.

    The league's own list rather than the nine this app prices players by: a
    league scoring double-doubles shows them, and one without free throws does not.
    """
    return [
        CategoryLine(
            name=category.name,
            mine=_figure(category, mine.get(category.stat_id, "")),
            theirs=_figure(category, theirs.get(category.stat_id, "")),
            lead=_lead(category, mine.get(category.stat_id, ""), theirs.get(category.stat_id, "")),
        )
        for category in scored
    ]


def _figure(category: LeagueCategory, value: str) -> str:
    """A side's figure as every page prints it — a rate '.850', not '0.85' — or as Yahoo sent it where not a number."""
    return views.printed(value, rate=views.rate(category)) if views.number(value) is not None else value


Lead = Literal["mine", "theirs", "even"]


def _lead(category: LeagueCategory, mine: str, theirs: str) -> Lead | None:
    """Who is ahead, or None where either figure is not a number yet: a week to come prints a dash."""
    try:
        ours, other = float(mine), float(theirs)
    except ValueError:
        return None
    if ours == other:
        return "even"
    return "mine" if (ours < other) == category.fewer_wins else "theirs"


def score(lines: Sequence[CategoryLine]) -> tuple[int, int, int] | None:
    """Categories won, lost and level, from your side; None where nothing has been recorded."""
    leads = [line.lead for line in lines if line.lead is not None]
    if not leads:
        return None
    return leads.count("mine"), leads.count("theirs"), leads.count("even")


def settled(found: HeadToHead, tally: tuple[int, int, int] | None) -> WeekResult | None:
    """How a settled week ended for you: by its categories where `tally` counts them, else by its points; None
    before it is settled, or where the points do not read as numbers."""
    outcome = ended(found)
    if outcome is None:
        return None
    if tally is not None:
        won, lost, tied = tally
        return WeekResult(outcome=outcome, won=won, lost=lost, tied=tied)
    try:
        margin = round(float(found.mine.points) - float(found.opponent.points), 2)
    except ValueError:
        return None
    return WeekResult(outcome=outcome, margin=margin)


def headline(score: tuple[int, int, int]) -> Stat:
    """The week's score in categories, which is how a category week is won."""
    won, lost, _ = score
    tone: Tone = "good" if won > lost else "warning" if won < lost else "neutral"
    return Stat(label="Categories", value=written(score), tone=tone)


def written(score: tuple[int, int, int]) -> str:
    """'5-3-1': won, lost, level."""
    return "-".join(str(n) for n in score)


Stage = Literal["played", "playing", "to come"]
"""Where a week sits against the one being played."""


def stage(week: int, current: int) -> Stage:
    return "played" if week < current else "playing" if week == current else "to come"


def points(mine: WeekSide, theirs: WeekSide, when: Stage) -> list[Stat]:
    """A points week's score in fantasy points, as Yahoo totals them, and its projected final while games are left.

    A week to come has no score, only a projection, which each side's card
    carries already. Toned by who is ahead, since the week is won on the total.
    """
    stats: list[Stat] = []
    if when != "to come" and (score := _versus(mine.points, theirs.points)):
        stats.append(score.model_copy(update={"label": "Final" if when == "played" else "Live"}))
    if when == "playing" and (projected := _versus(mine.projected, theirs.projected)):
        stats.append(projected.model_copy(update={"label": "Projected"}))
    return stats


def _versus(mine: str, theirs: str) -> Stat | None:
    """Two totals side by side, toned for yours; None where either is not a number."""
    try:
        margin = float(mine) - float(theirs)
    except ValueError:
        return None
    tone: Tone = "good" if margin > 0 else "warning" if margin < 0 else "neutral"
    return Stat(label="", value=f"{mine} – {theirs}", tone=tone)


def total(side: WeekSide, when: Stage) -> str:
    """One side's fantasy points as its card heads them: scored, then Yahoo's projection while games are left."""
    scored = f"{side.points} pts" if side.points and when != "to come" else ""
    projected = f"{side.projected} proj" if side.projected and when != "played" else ""
    return " · ".join(part for part in (scored, projected) if part)


@dataclass(frozen=True)
class Today:
    """The day's real games, while the week shown is the one being played, and when each still to come tips off."""

    day: date
    """Today, in Pacific: the day the lineup is being set for."""
    games: Sequence[ScheduledGame]
    tipoff: Mapping[str, datetime] = field(default_factory=dict)
    """When each club's game starts, while it has not, by ESPN's abbreviation: Sleeper publishes the day
    alone. Empty where ESPN's scoreboard would not load, and the rows then say the day without the hour."""

    played: Mapping[str, Player] = field(default_factory=dict)
    """Each player's line from today's game, by Yahoo's key, as Yahoo keeps it: a dash in every category
    until he tips off. Empty where Yahoo would not give it, and the rows then say the game without it."""

    def game(self, club: str) -> ScheduledGame | None:
        """His club's game today, or None on a day it rests."""
        return next((g for g in self.games if g.opponent_of(club.upper()) is not None), None)


def side(
    name: str,
    record: str,
    points: str,
    roster: Sequence[Player] | None,
    readings: Mapping[str, Reading] | None = None,
    by_points: bool = False,
    scored: Sequence[LeagueCategory] = (),
    today: Today | None = None,
) -> Side:
    """One team in the week, its roster parted as Yahoo slots it: the lineup, the bench, the injured list.

    `roster` is None where no roster is shown; in a week played, it is as the
    week ended, each player carrying his line over it, read in the league's
    categories `scored`. `readings` are each player's week by Yahoo's key, which
    his row reads its games left and Yahoo's averages from (`views.cell`).
    `today` is the day's real games while the week is being played, None in
    any other: each row then says whether he plays today (`today_line`), and
    when, while his game is still to come; once it has tipped off, what he has
    done in it (`played_today`).
    """
    rows = list(roster or [])
    found = readings or {}

    def spot(player: Player) -> Spot:
        row = _spot(player, found.get(player.player_key), by_points, scored)
        if today is None or row.scoring is not None:
            return row
        game = today.game(player.team)
        row = row.model_copy(
            update={
                "today": today_line(game, player.team),
                "idle": game is None,
                "kickoff": today.tipoff.get(espn_club(player.team)) if game is not None else None,
            }
        )
        if game is None or game.status not in STATUS or (done := today.played.get(player.player_key)) is None:
            return row
        return played_today(row, done, game.status, by_points, scored)

    return Side(
        name=name,
        record=record,
        points=points,
        lineup=[spot(p) for p in rows if p.slot not in INJURED_SLOTS and p.slot != BENCH],
        bench=[spot(p).model_copy(update={"slot": ""}) for p in rows if p.slot == BENCH],
        # A player on the injured list was never going to play: no warning on his row.
        reserve=[spot(p).model_copy(update={"slot": "", "tone": "neutral"}) for p in rows if p.slot in INJURED_SLOTS],
    )


def played_today(row: Spot, done: Player, status: str, by_points: bool, scored: Sequence[LeagueCategory]) -> Spot:
    """His row once today's game has tipped off: what he has done in it, beside his week.

    In a category league, his line in each category as columns; in a points
    league, his fantasy points, live or final, with the week's figure beside
    them as the guess. Unchanged while Yahoo has nothing for him: a dash in
    every category is a game he has not checked into, which Yahoo still totals
    as nought points.
    """
    if all(views.number(figure) is None for figure in done.stats.values()):
        return row
    if by_points:
        return row.model_copy(
            update={
                "scored": fantasy(done.points),
                "scoring": "live" if status == "in_game" else "final",
                "projection": row.value,
            }
        )
    return row.model_copy(update={"line": line(done, scored)})


def today_line(game: ScheduledGame | None, club: str) -> str:
    """Whether his club plays today, as his row says it: 'vs TOR today', '@ BOS live', 'vs TOR final', 'no game today'.

    A lineup is set day by day, so a starter with no game today scores nothing
    until he is swapped for one who has. Sleeper publishes no tip-off time: the
    hour of a game to come is ESPN's, on the row beside this (`Today.tipoff`).
    """
    found = game.opponent_of(club.upper()) if game else None
    if game is None or found is None:
        return "no game today"
    opponent, home = found
    where = f"vs {opponent}" if home else f"@ {opponent}"
    return f"{where} {STATUS.get(game.status, 'today')}"


def _spot(
    player: Player, reading: Reading | None = None, by_points: bool = False, scored: Sequence[LeagueCategory] = ()
) -> Spot:
    """A player as his row reads: where he is slotted, his positions and club, and his week or his status.

    With a reading, the row's figure is his games left and Yahoo's averages for
    him, and any status moves beside his club; without one, the status is the
    figure. In a week played, what he did in it instead of what he is listed as
    today: his fantasy points as the figure, or his line in each category as columns.
    """
    about = f"{player.position} · {player.team}"
    if player.stats or player.points:
        points = fantasy(player.points)
        figures = line(player, scored)
        return Spot(
            player_id=player.player_key,
            slot=player.slot,
            player=player.name,
            detail=about if figures or not scored else f"{about} · no games",
            value=points,
            scoring="final" if points else None,
            scored=points,
            line=figures,
            as_of=player.line.as_of,
        )
    shown = views.cell(reading, by_points) if reading else ""
    return Spot(
        player_id=player.player_key,
        slot=player.slot,
        player=player.name,
        detail=f"{about} · {player.status}" if shown and player.status else about,
        value=shown or player.status,
        tone="warning" if ruled_out(player.status) else "neutral",
        games_left=reading.games if reading else None,
        as_of=views.printed_on(reading) if reading else player.line.as_of,
    )


def fantasy(printed: str) -> str:
    """Fantasy points as Yahoo prints them, without trailing zeros: '140.80' reads '140.8'."""
    try:
        return f"{float(printed):g}"
    except ValueError:
        return printed


def line(player: Player, scored: Sequence[LeagueCategory]) -> list[Stat]:
    """His week in each of the league's categories, in its order, as columns: a rate '.456', a count '143'.

    None where he played no games: a row of dashes says less than 'no games'.
    """
    figures = [player.stats.get(c.stat_id, "") for c in scored]
    if all(views.number(figure) is None for figure in figures):
        return []
    return [
        Stat(
            label=c.name,
            value=views.printed(figure, rate=views.rate(c)),
            better="lower" if c.fewer_wins else "higher",
        )
        for c, figure in zip(scored, figures, strict=True)
    ]


RESULT = {"won": "Won", "lost": "Lost", "drawn": "Tied"}


def result(found: HeadToHead) -> list[Stat]:
    """How a settled week ended for you, in a word; nothing before it is settled."""
    outcome = ended(found)
    if outcome is None:
        return []
    tone: Tone = "good" if outcome == "won" else "warning" if outcome == "lost" else "neutral"
    return [Stat(label="Result", value=RESULT[outcome], tone=tone)]


STATUS = {"in_game": "live", "complete": "final"}
"""Sleeper's game status, in the word a fixture row shows; a game still to come shows none."""


def match(game: ScheduledGame, roster: Sequence[Player], theirs: Sequence[Player] = ()) -> Match:
    """One real game, with your players in it and your opponent's.

    Sleeper publishes the day and a status, and no score.
    """
    day = parse_day(game.date)
    clubs = {game.home.upper(), game.away.upper()}

    def playing(side: Sequence[Player]) -> list[PlayerRef]:
        return [
            PlayerRef(player_id=p.player_key, name=p.name, detail=f"{p.position} · {p.slot or 'bench'}")
            for p in side
            if p.team.upper() in clubs
        ]

    return Match(
        label=weekday_day_month(day) if day else game.date,
        home=game.home,
        away=game.away,
        # Who has players in it is said by name, from `yours` and `theirs`.
        detail=STATUS.get(game.status, ""),
        yours=playing(roster),
        theirs=playing(theirs),
    )


Made = Mapping[date, tuple[int, int]]
"""The starts each side made on each day already played (`started`), yours then theirs."""


def started(slotted: Sequence[Player], minutes: Mapping[str, float], clubs: Collection[str]) -> int:
    """The starts a side made on a day played: its players slotted to score that day who took the floor.

    `minutes` are the day's box scores by Yahoo's key (`Feeds.minutes_on`); a
    player they cannot place is taken to have played where his club did (`clubs`),
    rather than read as a night sat out.
    """
    return sum(
        1
        for p in slotted
        if p.slot not in UNSTARTED_SLOTS
        and (minutes[p.player_key] > 0 if p.player_key in minutes else p.team.upper() in clubs)
    )


def lineup_days(
    week: lineup.Week,
    roster: Sequence[Player],
    theirs: Sequence[Player],
    backs: lineup.Backs,
    start: date,
    made: Made | None = None,
) -> list[LineupDay]:
    """Every day from `start` to the week's end, in order, with its games and the games each side's lineup can start
    on it (`lineup.nightly`): the same count as the games left the header races (`Side.starts_left`), so nobody in an
    injured slot or ruled out that day, and no more than the slots seat. A day already played that `made` holds says
    the starts each side did make instead: today's statuses say nothing of a night gone. A day with no games (the
    All-Star break) is kept, with nothing on it, so the week keeps its shape."""
    made = made or {}
    projected = lineup.nightly(roster, week, backs), lineup.nightly(theirs, week, backs)
    mine = {**projected[0], **{day: counts[0] for day, counts in made.items()}}
    others = {**projected[1], **{day: counts[1] for day, counts in made.items()}}
    games = Counter(day for g in week.games if (day := parse_day(g.date)) is not None)
    days = [start + timedelta(days=n) for n in range((week.end - start).days + 1)]
    return [
        LineupDay(
            label=weekday_day_month(day),
            day=day,
            games=games[day],
            yours=mine.get(day, 0),
            theirs=others.get(day, 0),
        )
        for day in days
    ]


def grid_periods(
    week: lineup.Week, days: Sequence[LineupDay], roster: Sequence[Player], backs: lineup.Backs
) -> list[GridPeriod]:
    """Each of `days` as a grid's column: both lineups' starts on it (`lineup_days`), the slots yours leaves open
    and the positions a pickup could start at in them (`lineup.open_positions`); none open on a day played or idle."""
    fitting = lineup.open_positions(roster, week, backs, POSITIONS)
    return [
        GridPeriod(
            key=d.day.isoformat(),
            label=" ".join(d.label.split()[:2]),
            title=d.label,
            yours=d.yours,
            theirs=d.theirs,
            open=max(0, len(week.slots) - d.yours) if d.day >= week.today and d.games else 0,
            fits=fitting.get(d.day, []),
        )
        for d in days
    ]


def grid(
    week: lineup.Week,
    days: Sequence[LineupDay],
    periods: Sequence[GridPeriod],
    strength: schedule_grid.Strengths,
    sides: tuple[Sequence[Player], Sequence[Player]],
) -> ScheduleGrid:
    """A week of daily lineups as a schedule grid: a row per club with its games each day, the clubs each side's
    players are on, the days fewer clubs play (off-nights) and each club's back-to-backs."""
    at = {d.day: i for i, d in enumerate(days)}
    fixtures = [(at[day], g.home, g.away) for g in week.games if (day := parse_day(g.date)) is not None and day in at]
    mine, others = Counter(p.team.upper() for p in sides[0]), Counter(p.team.upper() for p in sides[1])
    held = {club: (mine[club], others[club]) for club in {*mine, *others}}
    found = schedule_grid.rows(periods, fixtures, strength, held)
    marked = schedule_grid.off(periods, found)
    dated = [d.day for d in days]
    figures = {
        schedule_grid.OFF_NIGHTS.label: lambda row: schedule_grid.off_nights(row, marked),
        schedule_grid.BACK_TO_BACKS.label: lambda row: schedule_grid.back_to_backs(row, dated),
    }
    return ScheduleGrid(
        period="day",
        periods=marked,
        rows=schedule_grid.with_figures(found, figures),
        figures=[schedule_grid.OFF_NIGHTS, schedule_grid.BACK_TO_BACKS],
        positions=list(POSITIONS),
        groups=position_groups(week.slots),
    )


def position_groups(slots: Sequence[str]) -> list[PositionGroup]:
    """The league's lineup slots that take more than one position but not every one, in lineup order: G for PG and
    SG, F for SF and PF, as `rules.fits` lets each slot take them. A filter by one of them means its positions."""
    found: dict[str, list[str]] = {}
    for slot in slots:
        takes = [position for position in POSITIONS if fits(slot, position)]
        if 1 < len(takes) < len(POSITIONS):
            found.setdefault(slot, takes)
    return [PositionGroup(label=slot, positions=takes) for slot, takes in found.items()]


NOT_FINAL = Stat(label="Schedule", value="not final", tone="warning")
"""What a week's header says while the NBA has days of it left to schedule."""

THIN_DAY = 3
"""Fewer games than this on a day inside the regular season is a day the schedule may not have filled.

A normal day has five to a dozen; a holiday has none, but only one at a time."""

UNFILLED_RUN = 3
"""How many thin days in a row it takes to read as unscheduled rather than as a quiet stretch."""

CUP_KNOCKOUTS = (12, range(1, 21))
"""The NBA Cup's knockout weeks, 1-20 December, by month and days: the NBA schedules the clubs knocked out
of the Cup for them only once its group stage ends, so until then Sleeper's and ESPN's schedules both
leave those clubs' games out. The one window it is read in: the All-Star break is as long a run of
empty days, and is final."""


ONE_DAY = timedelta(days=1)


def unsettled(games: Iterable[ScheduledGame], start: date, end: date) -> list[date]:
    """The days between `start` and `end` the NBA has yet to schedule, in order; none where it has.

    A day is thin with fewer than `THIN_DAY` games, between the season's first
    game and its last, in the Cup's knockout weeks (`CUP_KNOCKOUTS`); it is
    unsettled in a run of `UNFILLED_RUN` thin days or more. Read off the whole
    season's schedule, so a run crossing either end of the window still counts,
    and so once the NBA fills the days in, nothing is flagged.
    """
    counts = Counter(day for game in games if (day := parse_day(game.date)) is not None)
    if not counts:
        return []
    first, last = min(counts), max(counts)
    month, days = CUP_KNOCKOUTS

    def thin(day: date) -> bool:
        return first < day < last and day.month == month and day.day in days and counts[day] < THIN_DAY

    def run(day: date) -> int:
        """How many thin days in a row `day` sits among: bounded, since only the knockout weeks can be thin."""
        low = high = day
        while thin(low - ONE_DAY):
            low -= ONE_DAY
        while thin(high + ONE_DAY):
            high += ONE_DAY
        return (high - low).days + 1

    window = (start + n * ONE_DAY for n in range((end - start).days + 1))
    return [day for day in window if thin(day) and run(day) >= UNFILLED_RUN]


def not_final(unscheduled: Sequence[date]) -> str:
    """The line a week's fixtures carry while days of it are unscheduled: 'Schedule not final: no games yet 4-11 Dec.'"""
    if not unscheduled:
        return ""
    return f"Schedule not final: no games yet {span(unscheduled[0], unscheduled[-1])}."


def board(
    found: HeadToHead,
    weeks: WeekRange,
    records: Mapping[str, str],
    roster: Sequence[Player] | None,
    theirs: Sequence[Player] | None,
    categories_scored: Sequence[LeagueCategory] | None,
    readings: Mapping[str, Reading] | None = None,
    unscheduled: Sequence[date] = (),
    today: Today | None = None,
) -> Summary:
    """One week's head-to-head, and where it sits in the season.

    `records` is each team's record by key. `roster` is yours and `theirs` the
    opponent's where rosters are shown, and None where they are not: in a week
    played, as it ended, each player with his line over it.
    `categories_scored` is the league's own list, None for a points league.
    `readings` are every shown player's week, by Yahoo's key. `unscheduled` are
    the week's days the NBA has yet to schedule (`unsettled`), which the header
    says, since every games-left count below it is short by them. `today` is
    the day's real games while the week is the one being played (`side`).
    """
    window = f"Week {weeks.week} · {span(found.start, found.end)}"
    pending = [NOT_FINAL] if unscheduled else []
    if categories_scored is None:
        # Won on the fantasy-point total, which Yahoo keeps: the categories behind it win nothing.
        when = stage(weeks.week, weeks.current)
        return Summary(
            headline=[*result(found), *points(found.mine, found.opponent, when), *pending],
            result=settled(found, None),
            mine=side(
                found.mine.name,
                records.get(found.mine.team_key, ""),
                total(found.mine, when),
                roster,
                readings,
                True,
                today=today,
            ),
            opponent=side(
                found.opponent.name,
                records.get(found.opponent.team_key, ""),
                total(found.opponent, when),
                theirs,
                readings,
                True,
                today=today,
            ),
            window=window,
            weeks=weeks,
        )
    lines = categories(categories_scored, found.mine.stats, found.opponent.stats)
    tally = score(lines)
    return Summary(
        headline=[*result(found), *([headline(tally)] if tally else []), *pending],
        result=settled(found, tally),
        mine=side(
            found.mine.name,
            records.get(found.mine.team_key, ""),
            written(tally) if tally else "",
            roster,
            readings,
            scored=categories_scored,
            today=today,
        ),
        opponent=side(
            found.opponent.name,
            records.get(found.opponent.team_key, ""),
            written((tally[1], tally[0], tally[2])) if tally else "",
            theirs,
            readings,
            scored=categories_scored,
            today=today,
        ),
        categories=lines,
        window=window,
        weeks=weeks,
    )


def off_il(roster: Sequence[Player]) -> list[Action]:
    """Each player held in an injured slot his status no longer qualifies him for.

    Yahoo holds every add while one sits there, so it comes before any other
    move. Activating him needs an active roster spot, which may mean a drop.
    """
    items = []
    for player in roster:
        if not stranded(player.slot, player.status):
            continue
        status = f"listed {player.status}" if player.status else "cleared to play"
        items.append(
            Action(
                kind="lineup",
                urgency="now",
                title=f"Move {player.name} off {player.slot}",
                reason=f"{player.name} is {status}. Adds locked until he leaves {player.slot}; needs an open roster spot.",
                when="first",
                player_id=player.player_key,
                key=f"il:{player.player_key}:{player.status.upper() or 'ACTIVE'}",
            )
        )
    return items


def adds(used: int, limit: int) -> list[Stat]:
    """The week's add budget, as what is left of it.

    The one figure the week turns on: an exhausted budget is the constraint
    the whole report bends around, turning every recommendation into a
    MONITOR, so it warns. The team's name is the page's title already, and
    the roster's size is My team's to say.
    """
    left = max(0, limit - used)
    return [Stat(label="Adds left", value=f"{left} of {limit}", tone="good" if left else "warning")]


def volume(mine: int, theirs: int, streams: int = 0) -> list[Stat]:
    """'Games left 39 vs 41 (+3 if they stream)': the games each side's lineups can start over the rest of the
    week, yours first, and the starts your opponent's adds left could still stream in.

    A basketball week is won on games as much as on who plays them, so being
    behind on them warns, as does a lead their adds left could take back: it
    is what a stream makes up.
    """
    tone: Tone = "warning" if mine < theirs + streams else "good" if mine > theirs else "neutral"
    return [Stat(label="Games left", value=f"{mine} vs {theirs}{if_streamed(streams)}", tone=tone)]


def with_starts(board: Summary, volume: tuple[int, int] | None) -> Summary:
    """`board` with each side's starts left as its slots seat them (`Side.starts_left`): the one count the race in
    games, a stream's urgency (`actions.Plan.behind`) and the week's margins all read. As it was without one."""
    if volume is None or board.mine is None or board.opponent is None:
        return board
    mine, theirs = volume
    return board.model_copy(
        update={
            "mine": board.mine.model_copy(update={"starts_left": mine}),
            "opponent": board.opponent.model_copy(update={"starts_left": theirs}),
        }
    )


def if_streamed(streams: int) -> str:
    """' (+3 if they stream)': the starts the opponent's adds left could still add; nothing for none."""
    return f" (+{streams} if they stream)" if streams else ""


# ── the real games, from Sleeper ────────────────────────────────────


class ScheduleSource(Protocol):
    """What the basketball provider reads the real games of a matchup week through.
    See `SleeperNBASource` for why it exists.
    """

    def get_remaining_games(self, team_abbr: str, start_date: date, end_date: date, now: datetime | None = None) -> int:
        """Count a club's not-yet-played games inside a matchup window.

        Raises:
            PlatformError: the schedule would not load.
        """
        ...

    def get_remaining_games_bulk(
        self, team_abbrs: list[str], start_date: date, end_date: date, now: datetime | None = None
    ) -> dict[str, int]:
        """One schedule load and one `now` for every club asked about.

        Empty where the schedule would not load: games left unknown, never nought.
        """
        ...

    def games_between(self, start_date: date, end_date: date) -> list[ScheduledGame]:
        """Every real game dated inside a matchup window, in date order.

        Raises:
            PlatformError: the schedule would not load.
        """
        ...

    def games_left(self, start_date: date, end_date: date, now: datetime | None = None) -> list[ScheduledGame]:
        """The games inside a matchup window still to tip off, in date order.

        Raises:
            PlatformError: the schedule would not load.
        """
        ...

    def unscheduled(self, start_date: date, end_date: date) -> list[date]:
        """The days inside a matchup window the NBA has yet to schedule (`unsettled`); none where the schedule
        would not load, which leaves games left unknown already."""
        ...

    def games_today(self, now: datetime | None = None) -> tuple[date, list[ScheduledGame]] | None:
        """Today's date in Pacific, and every real game on it whatever its status: none on a day the NBA rests.
        None where the schedule would not load: no rows then say whether he plays today, rather than every
        one saying he does not."""
        ...


class SleeperNBASchedule:
    """The real games of a basketball matchup week, and how many each club has left.

    Loads the season's schedule once and keeps it: a report asks about every
    club in a matchup, and refetching it per question would be the whole cost
    of the page.
    """

    def __init__(self, client: SleeperNBASource, season: str | None = None) -> None:
        self.client = client
        self._season = season
        self._schedule: dict[str, list[ScheduledGame]] | None = None

    def get_remaining_games(self, team_abbr: str, start_date: date, end_date: date, now: datetime | None = None) -> int:
        """Count a club's not-yet-played games inside a matchup window.

        Two notions of time, kept apart the same way they always were: the
        window test compares date labels, which is what Yahoo's matchup dates
        also are, and the has-it-happened test is decided on the day in
        Pacific — the zone the league schedules by.

        Sleeper publishes a date and a status but no tip-off instant, so a game
        today counts only while its status still says it has not started, and a
        stale status on a past date cannot resurrect a played game.

        Raises:
            SleeperAPIError: the schedule would not load.
        """
        today = self._today(now)
        return sum(
            1
            for game in self._team_schedule().get(team_abbr.upper(), [])
            if self._is_remaining(game, start_date, end_date, today)
        )

    def get_remaining_games_bulk(
        self, team_abbrs: list[str], start_date: date, end_date: date, now: datetime | None = None
    ) -> dict[str, int]:
        """One schedule load and one `now` for every club asked about.

        Empty where the schedule would not load: games left are then unknown,
        and a nought for every club would read as a week nobody plays.
        """
        moment = now or datetime.now(tz=PACIFIC)
        try:
            return {
                abbr.upper(): self.get_remaining_games(abbr, start_date, end_date, now=moment)
                for abbr in set(team_abbrs)
            }
        except SleeperAPIError as e:
            logger.warning(f"Continuing without games left, the basketball schedule would not load: {e}")
            return {}

    def games_between(self, start_date: date, end_date: date) -> list[ScheduledGame]:
        """Every real game dated inside a matchup window, in date order, each once.

        Raises:
            SleeperAPIError: the schedule would not load.
        """
        games = {id(g): g for club in self._team_schedule().values() for g in club}.values()
        inside = [g for g in games if (day := parse_day(g.date)) is not None and start_date <= day <= end_date]
        return sorted(inside, key=lambda g: (g.date, g.away, g.home))

    def games_left(self, start_date: date, end_date: date, now: datetime | None = None) -> list[ScheduledGame]:
        """The games inside a matchup window still to tip off, in date order, counted as `get_remaining_games` counts.

        Raises:
            SleeperAPIError: the schedule would not load.
        """
        today = self._today(now)
        return [
            g for g in self.games_between(start_date, end_date) if self._is_remaining(g, start_date, end_date, today)
        ]

    def unscheduled(self, start_date: date, end_date: date) -> list[date]:
        """The days inside a matchup window the NBA has yet to schedule (`unsettled`), read off the whole season.

        None where the schedule would not load: games left are unknown then, not short.
        """
        try:
            games = {id(g): g for club in self._team_schedule().values() for g in club}.values()
        except SleeperAPIError as e:
            logger.warning(f"Reading the schedule as final, it would not load: {e}")
            return []
        return unsettled(games, start_date, end_date)

    def games_today(self, now: datetime | None = None) -> tuple[date, list[ScheduledGame]] | None:
        today = self._today(now)
        try:
            games = {id(g): g for club in self._team_schedule().values() for g in club}.values()
        except SleeperAPIError as e:
            logger.warning(f"Showing rows without today's games, the schedule would not load: {e}")
            return None
        return today, sorted((g for g in games if parse_day(g.date) == today), key=lambda g: (g.away, g.home))

    @staticmethod
    def _is_remaining(game: ScheduledGame, start: date, end: date, today: date) -> bool:
        played = parse_day(game.date)
        if played is None or not (start <= played <= end):
            return False
        if played < today:
            return False
        # Today's game turns on the status; a future one is remaining whatever
        # a possibly-stale status says.
        return played > today or game.status == "pre_game"

    def _team_schedule(self) -> dict[str, list[ScheduledGame]]:
        if self._schedule is None:
            by_team: dict[str, list[ScheduledGame]] = {}
            for game in self.client.get_nba_schedule(self._schedule_season()):
                for club in (game.home, game.away):
                    if club:
                        by_team.setdefault(club, []).append(game)
            self._schedule = by_team
        return self._schedule

    def _schedule_season(self) -> str:
        """The season whose fixtures are still to be played, which is the one
        the game itself is pointing at even while it has not started."""
        return self._season or self.client.get_nba_state().season

    @staticmethod
    def _today(now: datetime | None) -> date:
        moment = now or datetime.now(tz=PACIFIC)
        return moment.astimezone(PACIFIC).date()
