"""The week as a manager reads it: a competition's own summary, with what the generic engines add to it.

The provider describes the week; the forecast says how likely it is to be
won and what each move does to that; the season says what it is worth to the
playoffs; the manager's own decisions say which items to hide. Put together
here, once, rather than by whichever entry point is showing it — the order
matters (the forecast ranks the to-do list before the decisions mark it), and
so does what to do when one of them fails, which is to show the week without
it: a page that failed over a forecast would show nothing.
"""

import logging
from dataclasses import dataclass, field

from thefrontoffice.application.accuracy import ForecastLog
from thefrontoffice.application.answers import Answers
from thefrontoffice.application.builds import Builds, applied
from thefrontoffice.application.contest import contest
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.fitting import ranked as by_needs
from thefrontoffice.application.forecasting import ForecastEngine, ranked
from thefrontoffice.application.items import ItemDecisions
from thefrontoffice.application.plans import RosterPlans
from thefrontoffice.application.race import RaceEngine
from thefrontoffice.application.scouting import last_judgment, with_verdicts
from thefrontoffice.application.season import SeasonEngine
from thefrontoffice.application.watchlist import WatchedPlayers
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import (
    MAX_PAGE,
    NEEDS_SORT,
    Action,
    CategoryLine,
    Forecast,
    LeagueSchedule,
    MatchupInput,
    MoveBudget,
    PickupChance,
    PlayerCard,
    PlayerPage,
    PlayerQuery,
    PlayoffOdds,
    Side,
    Spot,
    Summary,
    TeamNeeds,
    WeekGlance,
    adds,
)
from thefrontoffice.domain.ports import (
    AnswerStore,
    ClaimWindowProvider,
    MoveBudgetProvider,
    TeamNeedsProvider,
    TradeMarketProvider,
    WeekProvider,
)

logger = logging.getLogger(__name__)

NEEDS_POOL = 100
"""How much of the competition's own ranking a wire ranked by your needs re-ranks: its best hundred. Further down,
a player who gives a lot of one category gives too little of the rest to be worth an add; those keep its order."""


@dataclass(frozen=True)
class WeekView:
    """The week, and what each engine made of it: figures, for an entry point to put into words."""

    summary: Summary
    """The provider's week, its to-do list ranked by the forecast, each item carrying the last verdict
    on it and marked with the manager's decisions."""
    forecast: Forecast | None = None
    odds: PlayoffOdds | None = None


@dataclass(frozen=True)
class SeasonView:
    """The league beyond this week, with every team's playoff chance and this week's chance of winning."""

    schedule: LeagueSchedule
    odds: PlayoffOdds | None = None
    win: float | None = None


@dataclass(frozen=True)
class WirePage:
    """A page of free agents, and what each would do to this week's chance of winning."""

    page: PlayerPage
    chances: list[PickupChance] = field(default_factory=list)
    priced: bool = False
    """Whether the page was put to the forecast at all, as against priced to no effect — every game under way."""


class WeekEngine:
    """One competition's week, season and wire, with the generic engines' answers attached.

    `forecast` and `season` are None for a competition that cannot be
    simulated; the week is then the provider's alone. `budget` is None for
    one that rations no moves, or cannot say what is left of them; `claims` for
    one without waivers; `needs` for one that cannot say what a team is short of. `builds` is each league's build,
    whose punted categories a wire ranked by your needs leaves out; None keeps every category.
    """

    def __init__(
        self,
        provider: WeekProvider,
        *,
        key: str,
        decisions: ItemDecisions,
        answers: AnswerStore,
        forecast: ForecastEngine | None,
        season: SeasonEngine | None,
        budget: MoveBudgetProvider | None,
        claims: ClaimWindowProvider | None,
        plans: RosterPlans | None = None,
        watching: WatchedPlayers | None,
        log: DecisionLog | None = None,
        needs: TeamNeedsProvider | None = None,
        builds: Builds | None = None,
        forecasts: ForecastLog | None = None,
        trading: TradeMarketProvider | None = None,
        race: RaceEngine | None = None,
    ):
        """
        Args:
            trading: where the league's trade window is read; a trade item is dropped while it is closed.
            race: the playoff race, whose line for you the to-do list carries while this week can settle it.
        """
        self.provider = provider
        self.race = race
        self.trading = trading
        self.builds = builds
        self.log = log
        self.forecasts = forecasts
        self.key = key
        self.decisions = decisions
        self.answers = Answers(answers)
        self.forecast = forecast
        self.season_engine = season
        self.budget = budget
        self.claims = claims
        self.plans = plans
        self.watching = watching
        self.needs = needs

    def week(self, league_id: str) -> WeekView:
        """The week as it stands, with the chance of winning it and what it is worth to the playoffs."""
        summary = self.provider.summary(league_id).model_copy(update={"budget": self._budget(league_id)})
        forecast = self._forecast(league_id)
        if forecast is not None:
            summary = summary.model_copy(
                update={
                    "categories": _with_chances(summary.categories, forecast[0]),
                    "mine": _ranged(summary.mine, forecast[0]),
                    "opponent": _ranged(summary.opponent, forecast[0]),
                }
            )
        summary = summary.model_copy(update={"actions": self._marked(league_id, summary.actions, forecast)})
        self._observe(league_id, summary, forecast)
        if forecast is not None:
            # After the decisions, so a move the manager hid is not offered as one that turns a margin.
            summary = summary.model_copy(update={"contest": contest(summary, *forecast)})
        return WeekView(summary=summary, forecast=forecast[0] if forecast else None, odds=self._odds(league_id))

    def day(self, league_id: str, summary: Summary) -> Summary:
        """A day of the week being played (`summary`, the provider's day) with the week's margins as they stood
        entering it (`ForecastEngine.day`). A weekly matchup is won on its totals, so a day's chances are the
        week's conditioned on every day before it, not a contest of the day's own games. The day as it was where
        it cannot be rebuilt.
        """
        days = summary.days
        if self.forecast is None or days is None:
            return summary
        try:
            found = self.forecast.day(league_id, days.day)
        except FrontOfficeError as e:
            logger.warning(f"Showing the day without its chances: {e}")
            return summary
        if found is None:
            return summary
        summary = summary.model_copy(update={"contest": contest(summary, *found)})
        if days.today is None or days.day < days.today:
            # A day gone by was played: its rows show what happened, and a range of what might have is no help.
            return summary
        return summary.model_copy(
            update={"mine": _ranged(summary.mine, found[0]), "opponent": _ranged(summary.opponent, found[0])}
        )

    def to_do(self, league_id: str) -> WeekGlance:
        """The week's to-do list alone, exactly as `week` ranks and marks it (none where the competition has none),
        with your record, opponent, chance of winning the week and the moves left to make.

        What an inbox across leagues reads: the playoff odds are the week page's, and cost a season's simulation.
        """
        summary = self.provider.summary(league_id)
        forecast = self._forecast(league_id)
        actions = self._marked(league_id, summary.actions, forecast)
        self._observe(league_id, summary.model_copy(update={"actions": actions}), forecast)
        return WeekGlance(
            actions=actions or [],
            record=summary.mine.record if summary.mine else "",
            win=forecast[0].win if forecast else None,
            window=summary.window,
            opponent=summary.opponent.name if summary.opponent is not None else "",
            budget=self._budget(league_id),
            race=self._race(league_id),
        )

    def _race(self, league_id: str) -> str:
        """Your playoff race in a line while this week can settle it; empty otherwise, or where it would not read."""
        if self.race is None:
            return ""
        try:
            return self.race.yours(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing the league without its playoff race: {e}")
            return ""

    def _observe(self, league_id: str, summary: Summary, forecast: tuple[Forecast, MatchupInput] | None = None) -> None:
        """The week's suggestions kept, and any kept before that the roster now shows made, dated; and the week's
        chance, where it is the first forecast of a week still being played."""
        week = summary.weeks.current if summary.weeks else None
        if self.log is not None and summary.mine is not None and summary.actions is not None:
            self.log.observe(self.key, league_id, summary.actions, summary.mine, week)
        if self.forecasts is not None and forecast is not None and week is not None and summary.result is None:
            self.forecasts.observe(self.key, league_id, week, forecast[0], begun=forecast[1].begun)

    def _tradable(self, league_id: str, actions: list[Action] | None) -> list[Action] | None:
        """The list without its trade items while the league takes no trades: a deadline passed is no time to sell."""
        if actions is None or self.trading is None or not any(a.kind == "trade" for a in actions):
            return actions
        if self.trading.trade_window(league_id).open:
            return actions
        return [a for a in actions if a.kind != "trade"]

    def _marked(
        self, league_id: str, actions: list[Action] | None, forecast: tuple[Forecast, MatchupInput] | None
    ) -> list[Action] | None:
        """The to-do list ranked by the forecast, then any planned move due, each add with the window its claim waits
        on, each item with the last verdict on it and the manager's decisions; first, an add for each watched player
        whose role opened."""
        actions = self._watched(league_id, actions)
        actions = self._tradable(league_id, actions)
        if forecast is not None:
            actions = ranked(actions, *forecast)
        if actions is None:
            return None
        # A planned move whose day has come is an item like any other, after the ranked ones.
        planned = self.plans.due(league_id) if self.plans is not None else []
        judged = with_verdicts(
            self._claimed(league_id, [*actions, *planned]), last_judgment(self.answers, self.key, league_id)
        )
        return self.decisions.apply(self.key, league_id, judged)

    def season(self, league_id: str) -> SeasonView:
        """The season, the table and the real games, with each team's playoff chance."""
        schedule = self.provider.schedule(league_id)
        odds = self._odds(league_id)
        if odds is None:
            return SeasonView(schedule=schedule)
        forecast = self._forecast(league_id)
        return SeasonView(schedule=schedule, odds=odds, win=forecast[0].win if forecast else None)

    def wire(self, league_id: str, query: PlayerQuery) -> WirePage:
        """One page of free agents, with what is left of the moves to add one by, each priced at what he would do
        to this week's chance. Asked by your needs (`NEEDS_SORT`), ranked by them (`by_needs`)."""
        page = (
            self._by_needs(league_id, query)
            if query.sort == NEEDS_SORT
            else self.provider.free_agents(league_id, query)
        )
        page = page.model_copy(update={"budget": self._budget(league_id), "players": self._waiting(league_id, page)})
        if self.forecast is None:
            return WirePage(page=page)
        try:
            chances, ranges = self.forecast.wire(league_id, [p.player_id for p in page.players])
        except FrontOfficeError as e:
            logger.warning(f"Showing free agents without their chance of winning: {e}")
            return WirePage(page=page)
        players = [
            p.model_copy(update={"range": ranges[p.player_id]}) if p.player_id in ranges else p for p in page.players
        ]
        return WirePage(page=page.model_copy(update={"players": players}), chances=chances, priced=True)

    def _by_needs(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        """A window onto the wire with the to-do list's adds first, then the competition's best `NEEDS_POOL` by fit
        to your needs, then the rest in its order; the page carries those adds as its `picks`.

        An add the pool's best do not hold is fetched by id, so the add the week's page names always leads this one,
        filters allowing.
        """
        picks = self._picks(league_id)
        asked = query.model_copy(update={"sort": "", "offset": 0, "limit": NEEDS_POOL})
        head = self.provider.free_agents(league_id, asked)
        wanted = [pid for pid in dict.fromkeys(a.player_id for a in picks) if not query.ids or pid in query.ids]
        held = {card.player_id for card in head.players}
        missing = [pid for pid in wanted if pid not in held]
        extra = (
            self.provider.free_agents(league_id, asked.model_copy(update={"ids": missing, "limit": MAX_PAGE})).players
            if missing
            else []
        )
        build = applied(self.builds, league_id)
        mine = self._mine(league_id)
        ordered = by_needs([*head.players, *extra], build.needs(mine) if mine is not None else None, wanted)
        rows = ordered[query.offset : query.offset + query.limit]
        short = query.limit - len(rows)
        if short > 0 and head.total > NEEDS_POOL:
            placed = {card.player_id for card in ordered}
            start = NEEDS_POOL + max(0, query.offset + len(rows) - len(ordered))
            more = query.model_copy(update={"sort": "", "offset": start, "limit": min(MAX_PAGE, short + len(extra))})
            rows += [c for c in self.provider.free_agents(league_id, more).players if c.player_id not in placed][:short]
        shown = {card.player_id for card in ordered}
        return head.model_copy(
            update={
                "players": rows,
                "offset": query.offset,
                "limit": query.limit,
                "picks": [a for a in picks if a.player_id in shown],
                "punted": build.punted if mine is not None else [],
            }
        )

    def _picks(self, league_id: str) -> list[Action]:
        """The to-do list's adds, in its order: the moves the week's page names."""
        try:
            actions = self.to_do(league_id).actions
        except FrontOfficeError as e:
            logger.warning(f"Ranking the wire without the to-do list's adds: {e}")
            return []
        return adds(actions)

    def _mine(self, league_id: str) -> TeamNeeds | None:
        """Your own team's needs; None where the competition cannot read them."""
        if self.needs is None:
            return None
        try:
            return next((n for n in self.needs.team_needs(league_id) if n.is_mine), None)
        except FrontOfficeError as e:
            logger.warning(f"Ranking the wire without your needs: {e}")
            return None

    def _watched(self, league_id: str, actions: list[Action] | None) -> list[Action] | None:
        """The list with an add for each watched player whose role opened and whom it does not already move."""
        if self.watching is None:
            return actions
        moved = {pid for a in actions or [] for pid in (a.player_id, a.replaces, a.drop) if pid}
        try:
            found = self.watching.items(league_id, moved)
        except FrontOfficeError as e:
            logger.warning(f"Showing the to-do list without the watchlist: {e}")
            return actions
        return [*(actions or []), *found] if found or actions is not None else None

    def _claimed(self, league_id: str, actions: list[Action]) -> list[Action]:
        """Each add with the window its claim waits on, where the player is on waivers."""
        ids = [a.player_id for a in actions if a.kind == "waiver" and a.player_id]
        if self.claims is None or not ids:
            return actions
        try:
            windows = {w.player_id: w for w in self.claims.claim_windows(league_id, ids)}
        except FrontOfficeError as e:
            logger.warning(f"Showing the to-do list without when its claims clear: {e}")
            return actions
        return [
            a.model_copy(update={"claim": windows[a.player_id]}) if a.kind == "waiver" and a.player_id in windows else a
            for a in actions
        ]

    def _waiting(self, league_id: str, page: PlayerPage) -> list[PlayerCard]:
        """The page's players, each on waivers with the window his claim waits on, as a to-do add carries it."""
        if self.claims is None or not page.players:
            return page.players
        try:
            windows = {
                w.player_id: w for w in self.claims.claim_windows(league_id, [p.player_id for p in page.players])
            }
        except FrontOfficeError as e:
            logger.warning(f"Showing free agents without when their claims clear: {e}")
            return page.players
        return [
            p.model_copy(update={"claim": windows[p.player_id]}) if p.player_id in windows else p for p in page.players
        ]

    def _budget(self, league_id: str) -> list[MoveBudget]:
        if self.budget is None:
            return []
        try:
            return self.budget.move_budget(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing the week without the moves left: {e}")
            return []

    def _forecast(self, league_id: str) -> tuple[Forecast, MatchupInput] | None:
        if self.forecast is None:
            return None
        try:
            return self.forecast.forecast(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing the week without a forecast: {e}")
            return None

    def _odds(self, league_id: str) -> PlayoffOdds | None:
        if self.season_engine is None:
            return None
        try:
            return self.season_engine.odds(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing the league without playoff odds: {e}")
            return None


def _ranged(side: Side | None, forecast: Forecast) -> Side | None:
    """`side` with each player's range on his row, where the forecast played his week."""
    if side is None or not forecast.ranges:
        return side

    def spots(rows: list[Spot]) -> list[Spot]:
        return [
            row.model_copy(update={"range": forecast.ranges[row.player_id]})
            if row.player_id in forecast.ranges
            else row
            for row in rows
        ]

    return side.model_copy(
        update={"lineup": spots(side.lineup), "bench": spots(side.bench), "reserve": spots(side.reserve)}
    )


def _with_chances(lines: list[CategoryLine], forecast: Forecast) -> list[CategoryLine]:
    """Each category's line with your chance of winning it, where the forecast played it out."""
    return [
        line.model_copy(update={"win": forecast.categories[line.name]}) if line.name in forecast.categories else line
        for line in lines
    ]
