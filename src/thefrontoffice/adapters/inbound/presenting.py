"""The engines' figures, put into the words and columns the inbound adapters show.

The engines answer in numbers — a chance of winning, a playoff chance, what a
free agent would do to the week — and say nothing about how a header reads.
That is the inbound side's to decide, and the web page and the terminal
decide it the same way, here, so "1% · margin −36 to −6" reads alike in both.
Only the generic figures are written here: a competition's own vocabulary
(xPts, adds, "5th of 14") is its provider's.
"""

from typing import Protocol

from thefrontoffice.application.season import chance_now
from thefrontoffice.application.week import SeasonView, WeekView, WirePage
from thefrontoffice.domain.models import (
    FIT_COLUMN,
    Action,
    Forecast,
    LeagueSchedule,
    PickupChance,
    PlayerPage,
    PlayerQuery,
    PlayoffOdds,
    ScheduleRow,
    Stat,
    Summary,
    Tone,
)

WIN_COLUMN = "Win"
"""The column a free agent's chance is shown in — beside the competition's own columns."""

NO_CHANGE = 0.0005
"""Below a twentieth of a point, a change in the chance of winning reads as none:
"+0.0%" claims a direction the simulation cannot tell apart from noise."""

NOTICEABLE_WIN = 0.005
"""Half a point of the chance of winning: the least a pickup on the page must move it by for the wire to show the
column at all."""


def win_change(change: float) -> str:
    """'+2.8%', '−0.4%', or 'no change': what a move does to the chance of winning."""
    if abs(change) < NO_CHANGE:
        return "no change"
    return f"{'+' if change > 0 else '−'}{abs(change):.1%}"


def week(view: WeekView) -> Summary:
    """The week's header led by the chance of winning — the first thing a matchup is opened to learn — and closed
    by what the week is worth to the playoffs, and each to-do item's effect on that chance in words."""
    summary = view.summary
    stats = [*([_win_chance(view.forecast)] if view.forecast is not None else []), *summary.headline]
    if view.odds is not None:
        stats.append(_stake(view.odds, view.forecast.win if view.forecast else None))
    actions = None if summary.actions is None else [priced(action) for action in summary.actions]
    return summary.model_copy(update={"headline": stats, "actions": actions})


def priced(action: Action) -> Action:
    """`action` with its effect on the chance of winning in words, where it was priced."""
    if action.win_change is None:
        return action
    change = action.win_change
    tone: Tone = "good" if change >= NO_CHANGE else "warning" if change <= -NO_CHANGE else "neutral"
    return action.model_copy(update={"chance": Stat(label=WIN_COLUMN, value=f"{win_change(change)} to win", tone=tone)})


def season(view: SeasonView) -> LeagueSchedule:
    """The league table with each team's playoff chance on its row, and yours in the season's header.

    Weighed by this week's forecast, as the week's header is: two figures for
    one chance reads as a bug.
    """
    schedule = view.schedule
    if view.odds is None:
        return schedule
    chance = chance_now(view.odds, view.win)
    # Your own row is the header's figure: every team's week is played as it is going, but
    # only yours has a forecast of its own lineups, and one chance shown twice must read the same twice.
    by_team = {t.team_id: t.playoffs for t in view.odds.teams}
    rows = [
        row.model_copy(update={"playoffs": f"{chance if row.is_mine else by_team[row.team_id]:.0%}"})
        if row.team_id in by_team
        else row
        for row in schedule.standings
    ]
    headline = [*schedule.headline, Stat(label="Playoffs", value=f"{chance:.0%}", tone=_playoff_tone(chance))]
    season = [_week_chance(row, view.odds, view.win) for row in schedule.season]
    return schedule.model_copy(update={"standings": rows, "headline": headline, "season": season})


def _week_chance(row: ScheduleRow, odds: PlayoffOdds, win: float | None) -> ScheduleRow:
    """`row` with your chance of winning it, while it is still to be decided and the season plays it.

    The week being played reads the week's own forecast where there is one, as its header does.
    """
    if row.outcome is not None or row.week not in odds.weeks:
        return row
    chance = win if row.is_current and win is not None else odds.weeks[row.week]
    return row.model_copy(update={"win": chance})


class Wire(Protocol):
    """Where a page of free agents comes from, each priced: the week engine."""

    def wire(self, league_id: str, query: PlayerQuery) -> WirePage: ...


def wire(engine: Wire, league_id: str, query: PlayerQuery) -> PlayerPage:
    """One page of free agents, with each priced player's chance in a column of its own; "—" for the rest.

    The chance is priced for the page alone — pricing four thousand players is
    a minute nobody waits — so it cannot rank the pool: sorting by it asks the
    competition for its own ranking, which puts the likeliest to help first,
    and orders that page by the chance, by the rule every list is ordered by.

    Shown only where it says something (`NOTICEABLE_WIN`): most pickups never
    reach this week's lineup, and a column of "no change" and ±0.2% is a
    column to read past. Kept while it is the sort, so the sort has its header.
    """
    asked = query.model_copy(update={"sort": ""}) if query.sort == WIN_COLUMN else query
    view = engine.wire(league_id, asked)
    if not view.priced:
        return view.page
    if query.sort != WIN_COLUMN and all(abs(c.win_change) < NOTICEABLE_WIN for c in view.chances):
        return view.page
    by_player: dict[str, PickupChance] = {c.player_id: c for c in view.chances}
    cards = []
    for card in view.page.players:
        chance = by_player.get(card.player_id)
        columns = _beside(card.columns, FIT_COLUMN, win_change(chance.win_change) if chance else "—")
        values = {**card.values, **({WIN_COLUMN: chance.win_change} if chance else {})}
        cards.append(card.model_copy(update={"columns": columns, "values": values}))
    if query.sort == WIN_COLUMN:
        cards = query.ordered(cards)
    return view.page.model_copy(update={"players": cards})


def _win_chance(forecast: Forecast) -> Stat:
    """One figure and its range: the chance alone hides how close it is."""
    tone: Tone = "good" if forecast.win >= 0.6 else "warning" if forecast.win <= 0.4 else "neutral"
    margin = forecast.margin
    value = f"{forecast.win:.0%} · margin {margin.low:+.0f} to {margin.high:+.0f}"
    return Stat(label="Win chance", value=f"{value} · provisional" if forecast.provisional else value, tone=tone)


def _stake(odds: PlayoffOdds, win: float | None) -> Stat:
    """What this week is worth to the playoffs: '99% win / 83% loss', or the one chance where it has no split.

    The chance weighed by this week's forecast is left out beside the split:
    it sits between the two, and next to them read as the same figure twice.
    It still tones the stat.
    """
    chance = chance_now(odds, win)
    value = (
        f"{odds.with_win:.0%} win / {odds.with_loss:.0%} loss"
        if odds.with_win is not None and odds.with_loss is not None
        else f"{chance:.0%}"
    )
    return Stat(label="Playoffs", value=value, tone=_playoff_tone(chance))


def _playoff_tone(chance: float) -> Tone:
    return "good" if chance >= 0.75 else "warning" if chance <= 0.25 else "neutral"


def _beside(columns: dict[str, str], after: str, value: str) -> dict[str, str]:
    """`columns` with the chance placed right after `after`, or last where there is no such column."""
    if after not in columns:
        return {**columns, WIN_COLUMN: value}
    placed: dict[str, str] = {}
    for name, text in columns.items():
        placed[name] = text
        if name == after:
            placed[WIN_COLUMN] = value
    return placed
