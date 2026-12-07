"""A category league's build: the categories given up, kept per league, and what the roster fits.

The build is a domain parameter (`Build`), not a filter on a page: the wire
ranked by your needs, the trades found and priced, and the shop all take it,
so a punted category weighs nought wherever categories are weighed. It is kept
here per league, and the engines that rank read it from here.

What the roster fits is read from your chance of taking each category in the
weeks left, where the competition projects them (`CategoryOddsProvider`), or
else from the season so far (`CategoryProfile`): the same table a page shows
as the evidence.
"""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from thefrontoffice.application.answers import Answers, is_current, scope
from thefrontoffice.application.fitting import ranked, standings
from thefrontoffice.domain.errors import FrontOfficeError, InvalidRequestError
from thefrontoffice.domain.models import (
    PLAYER_COLUMN,
    Build,
    BuildBuys,
    BuildChange,
    BuildPlan,
    CategoryProfile,
    ChancesFrom,
    PlayerCard,
    PlayerQuery,
    Shopping,
    TeamNeeds,
    TradeWindow,
    category_profile,
    fits,
)
from thefrontoffice.domain.ports import (
    AnswerStore,
    BuildStore,
    CategoryOddsProvider,
    CompetitionProvider,
    TeamNeedsProvider,
    UntouchableSource,
)

logger = logging.getLogger(__name__)

POOL = 100
"""How much of the wire a build's changes are read from: the competition's best hundred, as a wire ranked by your
needs re-ranks (`week.NEEDS_POOL`)."""

CLIMB_WITHIN = 10
"""The adds a build names come from the wire's first ten under it: a climb to fortieth is no pickup."""

CHANGES_SHOWN = 2
"""Adds named, and sells named: the one-line changes a build card lists of each."""

BUY_TRIES = 3
"""The players to sell a buy is searched for, in order, until one has a trade the other side takes: a shop each, so
past three the card waits on a search nobody asked for."""

SELL_SHARE = 0.4
"""The share of a player's value above the pool's that must sit in punted categories for him to be one to sell."""

SELL_LEAST = 0.5
"""How far above the pool, in its spread, a player must stand in the punted categories together to be one to sell:
half a category's spread. Less is a player whose punted value is a rounding, whatever share of his it is."""


def build_scope(key: str, league_id: str) -> str:
    """Where one league's build is kept, under the competition's registry key."""
    return scope("build", key, league_id)


class Builds:
    """One competition's builds, per league: what the ranking engines read, and what the page chooses."""

    def __init__(self, store: BuildStore, key: str) -> None:
        self._store = store
        self._key = key

    @property
    def key(self) -> str:
        """The competition's registry key the builds are kept under."""
        return self._key

    def of(self, league_id: str) -> Build:
        """The build chosen for the league; none punted where none was."""
        return self._store.build(build_scope(self._key, league_id)) or Build()

    def save(self, league_id: str, build: Build) -> None:
        self._store.save(build_scope(self._key, league_id), build)


class BuildEngine:
    """A league's category profile, the builds its roster fits, and the one chosen."""

    def __init__(
        self,
        provider: CompetitionProvider,
        *,
        builds: Builds,
        marks: UntouchableSource,
        odds: CategoryOddsProvider | None = None,
        needs: TeamNeedsProvider | None = None,
        shop: Callable[[str, str], Shopping] | None = None,
        window: Callable[[str], TradeWindow] | None = None,
        answers: AnswerStore | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """
        Args:
            marks: the manager's untouchables, never named to sell.
            odds: your chance of each category in the weeks left; None reads the fit off the season so far.
            needs: your team's needs, which the wire is ranked by; None names no adds or sells.
            shop: one of your players shopped under the league's build (`ShopEngine.shop`); None names no buy.
            window: whether the league takes trades now; while it does not, no buy is searched for or named.
            answers: where a buy is kept while the build, the day and both rosters hold; None searches every time.
        """
        self.provider = provider
        self.builds = builds
        self.marks = marks
        self.odds = odds
        self.needs = needs
        self.shop = shop
        self.window = window
        self.answers = Answers(answers) if answers is not None else None
        self.clock = clock

    def profile(self, league_id: str) -> CategoryProfile:
        """Every settled week against every category, with a record for each; empty in a points league."""
        return category_profile(self.provider.schedule(league_id).season)

    def plan(self, league_id: str) -> BuildPlan:
        """The build chosen, the builds the roster fits best, and what the chosen one changes; empty in a points
        league, where nothing is won category by category."""
        chances, source = self._chances(league_id)
        if not chances:
            return BuildPlan()
        categories = list(chances)
        build = self.builds.of(league_id).within(categories)
        return BuildPlan(
            categories=categories,
            build=build,
            fits=fits(chances),
            source=source,
            changes=self._changes(league_id, build, categories),
        )

    def choose(self, league_id: str, build: Build) -> BuildPlan:
        """Keep `build` for the league, and the plan under it.

        Raises:
            InvalidRequestError: it punts a category the league does not score, or half of them or more — a week
                is won on a majority.
        """
        chances, _ = self._chances(league_id)
        categories = list(chances)
        unknown = [name for name in build.punted if name not in categories]
        reasons = [f"{name!r} is not a category this league scores" for name in unknown]
        if categories and 2 * len(set(build.punted)) >= len(categories):
            reasons.append(f"a build keeps more than half of the {len(categories)} categories")
        if reasons or not categories:
            raise InvalidRequestError(reasons or ["this league is not won on categories"])
        self.builds.save(league_id, build.within(categories))
        return self.plan(league_id)

    def buys(self, league_id: str) -> BuildBuys:
        """The trade the chosen build points to: its players to sell, in order (`BUY_TRIES` at most), each shopped
        under the build until one has a target the other side would take. Kept against a fingerprint of the build
        and both rosters it reads — yours, and the partner's — so a trade or an add clears it the same day. None for
        no punt, nobody to sell, a competition that cannot shop, or no trade worth offering."""
        build = self.builds.of(league_id)
        if self.shop is None or not build.punted:
            return BuildBuys()
        if self.window is not None and not self.window(league_id).open:
            return BuildBuys()
        if self.answers is None:
            return self._buys(league_id)
        scoped = scope("buy", self.builds.key, league_id)
        kept = self.answers.latest(scoped, BuildBuys)
        inputs = self._fingerprint(league_id, build, kept.answer) if kept is not None else None
        if kept is not None and inputs is not None and is_current(kept, inputs):
            return kept.answer
        found = self._buys(league_id)
        inputs = self._fingerprint(league_id, build, found)
        if inputs is not None:
            self.answers.keep(scoped, inputs, found)
        return found

    def _fingerprint(self, league_id: str, build: Build, buys: BuildBuys) -> str | None:
        """The build, the day, your roster and the partner's of the buy in `buys`, as kept answers compare them;
        None where a roster will not load, which keeps nothing rather than something that cannot be checked."""
        try:
            rosters = [self.provider.roster(league_id)]
            rosters += [self.provider.roster_of(league_id, buy.team_id) for buy in buys.buys if buy.team_id]
        except FrontOfficeError as e:
            logger.warning(f"Searching the build's buy again, its rosters unread: {e}")
            return None
        held = ["/".join(sorted(card.player_id for card in roster)) for roster in rosters]
        return "|".join([",".join(build.punted), self.clock().date().isoformat(), *held])

    def _buys(self, league_id: str) -> BuildBuys:
        """The first of the build's players to sell whose shop has a target the other side would take, as a buy."""
        if self.shop is None:
            return BuildBuys()
        for sell in self._candidates(league_id):
            try:
                shopping = self.shop(league_id, sell.player_id)
            except FrontOfficeError as e:
                logger.warning(f"Showing the build without a buy: {e}")
                return BuildBuys()
            target = next((t for t in shopping.targets if t.call == "accept" and t.idea.receiving_ids), None)
            if target is None:
                continue
            idea = target.idea
            lifted = sorted((line for line in target.fit if line.change > 0), key=lambda line: -line.change)
            buy = BuildChange(
                kind="buy",
                player_id=idea.receiving_ids[0],
                name=idea.receiving[0],
                team=idea.team,
                team_id=idea.team_id,
                gives=sell.name,
                categories=[line.name for line in lifted[:2]],
            )
            return BuildBuys(buys=[buy])
        return BuildBuys()

    def _candidates(self, league_id: str) -> list[BuildChange]:
        """The build's players to sell, in the plan's order, as many as a buy is tried for (`BUY_TRIES`)."""
        chances, _ = self._chances(league_id)
        categories = list(chances)
        build = self.builds.of(league_id).within(categories)
        changes = self._changes(league_id, build, categories, limit=BUY_TRIES)
        return [change for change in changes if change.kind == "sell"]

    def _chances(self, league_id: str) -> tuple[dict[str, float], ChancesFrom]:
        """Your chance of each category a week: the weeks left where they can be projected, else the season so far."""
        if self.odds is not None:
            try:
                found = self.odds.category_odds(league_id)
            except FrontOfficeError as e:
                logger.warning(f"Reading the build's fit off the season so far: {e}")
                found = {}
            if found:
                return found, "forecast"
        return self.profile(league_id).chances(), "season"

    def _changes(
        self, league_id: str, build: Build, categories: Sequence[str], limit: int = CHANGES_SHOWN
    ) -> list[BuildChange]:
        """What `build` moves against no build: the free agents who climb the wire ranked by your needs, then your
        players whose value rests on what it punts. None for no punt, or where your needs cannot be read."""
        mine = self._mine(league_id) if build.punted else None
        if mine is None:
            return []
        try:
            pool = self.provider.free_agents(league_id, PlayerQuery(limit=POOL)).players
            roster = self.provider.roster(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing the build without what it changes: {e}")
            return []
        sells = self._sells(league_id, roster, pool, mine, build, categories)[:limit]
        if sells and self.window is not None and not self.window(league_id).open:
            sells = _droppable(sells, roster, pool, build.needs(mine))
        return [*_adds(pool, mine, build), *sells]

    def _sells(
        self,
        league_id: str,
        roster: Sequence[PlayerCard],
        pool: Sequence[PlayerCard],
        mine: TeamNeeds,
        build: Build,
        categories: Sequence[str],
    ) -> list[BuildChange]:
        marked = self.marks.of(league_id)
        found = []
        for card, punted, share, lost in _resting(roster, [*pool, *roster], build, categories, mine.fewer_wins):
            if card.player_id not in marked and share >= SELL_SHARE and lost >= SELL_LEAST:
                found.append(BuildChange(kind="sell", player_id=card.player_id, name=_name(card), categories=punted))
        return found

    def _mine(self, league_id: str) -> TeamNeeds | None:
        if self.needs is None:
            return None
        try:
            return next((n for n in self.needs.team_needs(league_id) if n.is_mine), None)
        except FrontOfficeError as e:
            logger.warning(f"Showing the build without what it changes: {e}")
            return None


def _droppable(
    sells: Sequence[BuildChange], roster: Sequence[PlayerCard], pool: Sequence[PlayerCard], needs: TeamNeeds
) -> list[BuildChange]:
    """The sells as drops, while no trade can be made: only those the best free agent on the wire ranked by `needs`
    stands above — the rest are worth more kept than replaced."""
    cards = {card.player_id: card for card in roster}
    found = []
    for sell in sells:
        card = cards.get(sell.player_id)
        if card is None or not pool:
            continue
        order = [c.player_id for c in ranked([*pool, card], needs, [])]
        if order.index(card.player_id) > 0:
            found.append(sell.model_copy(update={"kind": "drop"}))
    return found


def _adds(pool: Sequence[PlayerCard], mine: TeamNeeds, build: Build) -> list[BuildChange]:
    """The free agents in the wire's first `CLIMB_WITHIN` under `build` who stand higher than without it, most
    places first."""
    before = {card.player_id: place for place, card in enumerate(ranked(pool, mine, []))}
    after = ranked(pool, build.needs(mine), [])[:CLIMB_WITHIN]
    climbs = [
        BuildChange(
            kind="add",
            player_id=card.player_id,
            name=_name(card),
            places=before[card.player_id] - place,
            categories=card.helps,
        )
        for place, card in enumerate(after)
        if before[card.player_id] > place
    ]
    return sorted(climbs, key=lambda change: -change.places)[:CHANGES_SHOWN]


def _resting(
    roster: Sequence[PlayerCard],
    pool: Sequence[PlayerCard],
    build: Build,
    categories: Sequence[str],
    fewer_wins: Sequence[str],
) -> list[tuple[PlayerCard, list[str], float, float]]:
    """Each of `roster` with the punted categories he stands above the pool in, most first, the share of his
    standing above it across `categories` that sits in them, and how far above it they put him — the largest share
    first. Standing is read as the wire
    reads it (`fitting.standings`): a percentage by its impact on a team's rate where the competition reads one. A
    player above the pool in no punted category is left out."""
    found = []
    for card, read in zip(roster, standings(roster, categories, fewer_wins, pool), strict=True):
        above = {name: z for name, z in read.items() if z > 0}
        lost = {name: z for name, z in above.items() if not build.weight(name)}
        if lost:
            punted = sum(lost.values())
            found.append((card, sorted(lost, key=lambda name: -lost[name]), punted / sum(above.values()), punted))
    return sorted(found, key=lambda row: -row[2])


def _name(card: PlayerCard) -> str:
    return card.columns.get(PLAYER_COLUMN, card.player_id)


def applied(builds: Builds | None, league_id: str) -> Build:
    """The build a ranking takes for the league: the one chosen, or none where builds are not kept."""
    return builds.of(league_id) if builds is not None else Build()
