"""Fantasy football on Sleeper, standing in: the league platform, ESPN beside it, and a small league to play.

The default league is two teams in week 3; `league_client` and `at_week` give
it a schedule, both rosters and a matchup. Everything a test does not set is
the same every time, so a test states only what its rule turns on.
"""

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from support.espn import FakeESPN
from support.stores import FakeProjectionLog, FakeRankLog, FakeReserveLog, FakeStarterLog, FakeUntouchable
from thefrontoffice.adapters.outbound.competitions.nfl import evidence
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import current_lineup
from thefrontoffice.adapters.outbound.competitions.nfl.sleeper import SleeperNFLProvider
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.nfl.worth import lineup_value
from thefrontoffice.adapters.outbound.platforms.http import Batch
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    DraftPick,
    NFLGameLine,
    PlayerMeta,
    ScheduledGame,
    ScoringFormat,
    SeasonState,
    SeasonStats,
    SleeperBracket,
    SleeperLeague,
    SleeperMatchup,
    SleeperRoster,
    SleeperUser,
    Transaction,
    TrendingPlayer,
    WeeklyProjection,
)
from thefrontoffice.domain.errors import FrontOfficeError

SLEEPER_USER_ID = "user-1"


def proj(pid: str, name: str, pos: str, pts: float, team: str = "BUF", opp: str = "MIA") -> WeeklyProjection:
    return WeeklyProjection(player_id=pid, name=name, position=pos, team=team, opponent=opp, points=pts)


class FakeSleeper:
    """Stands in for SleeperClient."""

    def __init__(
        self,
        rosters: list[SleeperRoster] | None = None,
        projections: dict[str, WeeklyProjection] | None = None,
        league: SleeperLeague | None = None,
        matchups: list[SleeperMatchup] | None = None,
        trending: list[TrendingPlayer] | None = None,
        trending_error: Exception | None = None,
        season_stats: dict[str, dict[str, SeasonStats]] | None = None,
        season_stats_error: Exception | None = None,
        season_schedule: list[ScheduledGame] | None = None,
        schedule_error: Exception | None = None,
        transactions: dict[int, list[Transaction]] | None = None,
        transactions_error: Exception | None = None,
        game_lines: list[NFLGameLine] | None = None,
    ) -> None:
        self.game_lines = game_lines if game_lines is not None else []
        self.unloaded_weeks: set[int] = set()
        self.forgotten: list[str] = []
        """Each league whose cached reads were dropped, in order."""
        """Weeks whose bulk reads would not load: each a failure in what the readers return, as the client records it."""
        self.last_season_lines: list[NFLGameLine] = []
        self.season_stats = season_stats if season_stats is not None else {}
        self.season_stats_error = season_stats_error
        self.season_schedule = season_schedule if season_schedule is not None else []
        self.rules_asked: list[dict[str, float]] = []
        """The scoring rules every projection and stat line was asked for with, in order."""
        self.matchups_error: Exception | None = None
        self.players_catalog: dict[str, PlayerMeta] | None = None
        self.schedule_error = schedule_error
        self.transactions = transactions if transactions is not None else {}
        self.draft_picks: list[DraftPick] = []
        self.drafts: dict[str, list[DraftPick]] = {}
        """Picks of other drafts by draft id, where a test reads more than the league's own (`draft_picks`)."""
        self.past_leagues: dict[str, SleeperLeague] = {}
        """Leagues other than this one by id: the seasons a keeper league continues."""
        self.adp: dict[str, dict[str, float]] = {}
        self.adp_error: Exception | None = None
        self.draft_error: Exception | None = None
        self.transactions_error = transactions_error
        self.league = league or SleeperLeague(
            league_id="L1",
            name="Sunday Money",
            season="2026",
            total_rosters=12,
            scoring_format="pts_ppr",
            roster_positions=["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "DEF", "BN", "BN"],
        )
        self.rosters = (
            rosters
            if rosters is not None
            else [
                SleeperRoster(
                    roster_id=1,
                    owner_id=SLEEPER_USER_ID,
                    player_ids=["qb1", "rb1", "rb2"],
                    starter_ids=["qb1", "rb2"],
                    wins=2,
                    losses=1,
                    points_for=250.5,
                )
            ]
        )
        self.projections = projections or {}
        self.weekly_projections: dict[int, dict[str, WeeklyProjection]] = {}
        """Projections for particular weeks, where a test needs them to differ; `projections` otherwise."""
        self.matchups = matchups or []
        self.weekly_matchups: dict[int, list[SleeperMatchup]] = {}
        """Matchups for particular weeks, where a test needs them to differ; `matchups` otherwise."""
        self.trending = trending or []
        self.trending_error = trending_error
        self.matchup_fetches = 0

    def get_matchups_bulk(self, league_id: str, weeks: list[int]) -> Batch[int, list[SleeperMatchup]]:
        """Like the client's: a week that fails is recorded with why, and the read itself never raises."""
        batch: Batch[int, list[SleeperMatchup]] = self._unloaded(weeks)
        for week in weeks:
            if week not in batch.failures:
                try:
                    batch.values[week] = self.get_matchups(league_id, week)
                except FrontOfficeError as e:
                    batch.failures[week] = e
        return batch

    def _unloaded[V](self, weeks: list[int]) -> Batch[int, V]:
        return Batch(
            failures={w: SleeperAPIError(f"week {w} would not load") for w in weeks if w in self.unloaded_weeks}
        )

    def get_nfl_schedule(self, season: str) -> list[ScheduledGame]:
        if self.schedule_error:
            raise self.schedule_error
        return self.season_schedule

    def get_transactions(self, league_id: str, week: int) -> list[Transaction]:
        if self.transactions_error:
            raise self.transactions_error
        return self.transactions.get(week, [])

    def get_transactions_bulk(self, league_id: str, weeks: list[int]) -> Batch[int, list[Transaction]]:
        """Like the client's: a week that fails is recorded with why, and the read itself never raises."""
        batch: Batch[int, list[Transaction]] = self._unloaded(weeks)
        for week in weeks:
            if week not in batch.failures:
                try:
                    batch.values[week] = self.get_transactions(league_id, week)
                except FrontOfficeError as e:
                    batch.failures[week] = e
        return batch

    def get_draft_picks(self, draft_id: str) -> list[DraftPick]:
        if self.draft_error:
            raise self.draft_error
        if draft_id in self.drafts:
            return self.drafts[draft_id]
        return self.draft_picks if draft_id else []

    def get_league(self, league_id: str) -> SleeperLeague:
        if league_id not in self.past_leagues:
            raise SleeperAPIError(f"league {league_id} not found")
        return self.past_leagues[league_id]

    def get_adp(self, season: str) -> dict[str, dict[str, float]]:
        if self.adp_error:
            raise self.adp_error
        return self.adp

    def get_nfl_game_lines(
        self,
        season: str,
        weeks: list[int],
        positions: Collection[str],
        scoring: ScoringFormat,
        rules: Mapping[str, float],
    ) -> Batch[int, list[NFLGameLine]]:
        self.rules_asked.append(dict(rules))
        source = self.game_lines if season == self.get_nfl_state().season else self.last_season_lines
        batch: Batch[int, list[NFLGameLine]] = self._unloaded(weeks)
        batch.values.update({w: [line for line in source if line.week == w] for w in weeks if w not in batch.failures})
        return batch

    def get_season_stats(
        self, season: str, scoring: ScoringFormat, rules: Mapping[str, float]
    ) -> dict[str, SeasonStats]:
        self.rules_asked.append(dict(rules))
        if self.season_stats_error:
            raise self.season_stats_error
        return self.season_stats.get(season, {})

    week = 3
    """The NFL week in progress. Set it rather than replacing `get_nfl_state`."""

    def get_nfl_state(self) -> SeasonState:
        return SeasonState(week=self.week, season="2026", season_type="regular")

    def get_user(self, username: str) -> SleeperUser:
        return SleeperUser(user_id=SLEEPER_USER_ID, username=username, display_name=username)

    def get_leagues(self, user_id: str, season: str) -> list[SleeperLeague]:
        return [self.league]

    def get_rosters(self, league_id: str) -> list[SleeperRoster]:
        return self.rosters

    def get_league_users(self, league_id: str) -> dict[str, str]:
        return {SLEEPER_USER_ID: "Me", "user-2": "Rival"}

    def forget_league(self, league_id: str) -> int:
        self.forgotten.append(league_id)
        return 4

    bracket = SleeperBracket()
    """The league's playoff brackets: none drawn unless a test sets them."""
    bracket_error: Exception | None = None

    def get_bracket(self, league_id: str) -> SleeperBracket:
        if self.bracket_error:
            raise self.bracket_error
        return self.bracket

    def get_matchups(self, league_id: str, week: int) -> list[SleeperMatchup]:
        self.matchup_fetches += 1
        if self.matchups_error:
            raise self.matchups_error
        return self.weekly_matchups.get(week, self.matchups)

    def get_nfl_players(self) -> dict[str, PlayerMeta]:
        if self.players_catalog is not None:
            return self.players_catalog
        return {
            "qb1": PlayerMeta(player_id="qb1", name="Star QB", position="QB", team="BUF"),
            "rb1": PlayerMeta(player_id="rb1", name="Good RB", position="RB", team="BUF"),
            "rb2": PlayerMeta(player_id="rb2", name="Bad RB", position="RB", team="BUF"),
            "wr9": PlayerMeta(player_id="wr9", name="Waiver WR", position="WR", team="NYJ"),
            "bye1": PlayerMeta(player_id="bye1", name="Bye Guy", position="TE", team="LAR"),
            # Sleeper files every team defense in the same catalog under the
            # club's own abbreviation, named the way somebody says it — which
            # is also how a caller turns "BUF" into "Buffalo Bills".
            "BUF": PlayerMeta(player_id="BUF", name="Buffalo Bills", position="DEF", team="BUF"),
            "MIA": PlayerMeta(player_id="MIA", name="Miami Dolphins", position="DEF", team="MIA"),
            "NYJ": PlayerMeta(player_id="NYJ", name="New York Jets", position="DEF", team="NYJ"),
        }

    def get_projections(
        self, season: str, week: int, scoring: ScoringFormat, positions: Collection[str], rules: Mapping[str, float]
    ) -> dict[str, WeeklyProjection]:
        self.rules_asked.append(dict(rules))
        return self.weekly_projections.get(week, self.projections)

    def get_projections_bulk(
        self,
        season: str,
        weeks: list[int],
        scoring: ScoringFormat,
        positions: Collection[str],
        rules: Mapping[str, float],
    ) -> Batch[int, dict[str, WeeklyProjection]]:
        """Like the client's: a week that fails is recorded with why, and the read itself never raises."""
        batch: Batch[int, dict[str, WeeklyProjection]] = self._unloaded(weeks)
        for week in weeks:
            if week not in batch.failures:
                batch.values[week] = self.get_projections(season, week, scoring, positions, rules)
        return batch

    # Signature mirrors the real client exactly, defaults included: a fake that
    # accepts anything lets a miswired call through, which is how a mangled
    # `get_trending(client, "add")` once degraded silently to "(unavailable)".
    def get_trending(self, kind: str = "add", lookback_hours: int = 24, limit: int = 25) -> list[TrendingPlayer]:
        assert isinstance(kind, str), f"kind must be a string, got {type(kind).__name__}"
        if self.trending_error:
            raise self.trending_error
        return self.trending


def nfl_provider(
    client: FakeSleeper,
    espn: FakeESPN | None = None,
    untouchable: FakeUntouchable | None = None,
    starters: FakeStarterLog | None = None,
    pregame: FakeProjectionLog | None = None,
    reserves: FakeReserveLog | None = None,
    ranks: FakeRankLog | None = None,
) -> SleeperNFLProvider:
    """The NFL provider over these stand-ins, as bootstrap would wire it over the real clients."""
    return SleeperNFLProvider(
        username="me",
        client=client,
        espn=espn or FakeESPN(),
        untouchable=untouchable or FakeUntouchable(),
        starters=starters if starters is not None else FakeStarterLog(),
        pregame=pregame if pregame is not None else FakeProjectionLog(),
        reserves=reserves if reserves is not None else FakeReserveLog(),
        ranks=ranks if ranks is not None else FakeRankLog(),
    )


DEFAULT_PROJECTIONS = {
    "qb1": proj("qb1", "Star QB", "QB", 22.0),
    "rb1": proj("rb1", "Good RB", "RB", 18.0),
    "rb2": proj("rb2", "Bad RB", "RB", 4.0),
    "wr9": proj("wr9", "Waiver WR", "WR", 14.0, team="NYJ"),
}


def sched(week: int, day: str, home: str, away: str) -> ScheduledGame:
    return ScheduledGame(week=week, date=day, home=home, away=away)


SEASON_SCHEDULE = [
    sched(1, "2026-09-10", "KC", "BAL"),
    sched(1, "2026-09-13", "DAL", "NYG"),
    sched(1, "2026-09-14", "SF", "SEA"),
    sched(2, "2026-09-17", "MIA", "BUF"),
]


def league_client(**extra: Any) -> FakeSleeper:
    return FakeSleeper(
        projections=DEFAULT_PROJECTIONS,
        season_schedule=SEASON_SCHEDULE,
        rosters=[
            SleeperRoster(
                roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["qb1", "rb1"], starter_ids=["qb1"], wins=2
            ),
            SleeperRoster(roster_id=2, owner_id="them", player_ids=["rb2"], starter_ids=["rb2"], wins=3),
        ],
        matchups=[
            SleeperMatchup(roster_id=1, matchup_id=7, points=88.5),
            SleeperMatchup(roster_id=2, matchup_id=7, points=96.1),
        ],
        **extra,
    )


def at_week(week: int, **extra: Any) -> FakeSleeper:
    client = league_client(**extra)
    client.week = week
    return client


def game_line(
    pid: str, week: int, position: str = "WR", team: str = "KC", opponent: str = "LV", **stats: float
) -> NFLGameLine:
    """One player's line from one game, with whatever stats the test turns on."""
    return NFLGameLine(player_id=pid, week=week, team=team, opponent=opponent, position=position, stats=stats)


SLUMPING_TE = WeeklyProjection(player_id="te", name="Tyler End", position="TE", team="IND", opponent="NYG", points=10.0)
"""A starting tight end projected 10 who has scored 3 a game for a month: a slump (`nfl/slump.py`)."""


def slumping(other: WeeklyProjection, owned: bool = False, other_points: float = 9.0) -> FakeSleeper:
    """Week 9 of a league that starts one tight end, `SLUMPING_TE`, beside `other` — on his bench where `owned`,
    else on the wire — who has scored `other_points` every game.

    The starter scored 10 a game for four weeks on 8 yards a target, then 3 on 3, on the same 80% of snaps.
    """

    def games(pid: str, team: str, points: list[float], yards: list[float]) -> list[NFLGameLine]:
        return [
            game_line(
                pid,
                week,
                position="TE",
                team=team,
                opponent="HOU",
                pts_ppr=scored,
                off_snp=80.0,
                tm_off_snp=100.0,
                rec_tgt=6.0,
                rec_yd=gained,
            )
            for week, (scored, gained) in enumerate(zip(points, yards, strict=True), start=1)
        ]

    lines = games("te", "IND", [10.0] * 4 + [3.0] * 4, [48.0] * 4 + [18.0] * 4)
    lines += games(other.player_id, other.team, [other_points] * 8, [54.0] * 8)
    players = [SLUMPING_TE, other]
    client = FakeSleeper(
        projections={p.player_id: p for p in players},
        league=SleeperLeague(
            league_id="L1",
            name="Small",
            season="2026",
            total_rosters=2,
            scoring_format="pts_ppr",
            roster_positions=["TE", "BN", "BN"],
        ),
        rosters=[
            SleeperRoster(
                roster_id=1,
                owner_id=SLEEPER_USER_ID,
                player_ids=["te", other.player_id] if owned else ["te"],
                starter_ids=["te"],
            )
        ],
        game_lines=lines,
    )
    client.players_catalog = {
        p.player_id: PlayerMeta(player_id=p.player_id, name=p.name, position=p.position, team=p.team) for p in players
    }
    client.week = 9
    return client


def week_of(
    league: SleeperLeague,
    roster: SleeperRoster,
    projected: Sequence[WeeklyProjection],
    players: Mapping[str, PlayerMeta],
    *,
    week: int = 9,
    lines: Sequence[NFLGameLine] = (),
    projections: Mapping[str, WeeklyProjection] | None = None,
) -> Week:
    """A week built by hand, without a provider: `roster` fielding `projected`, its evidence gathered from `lines`.

    For a module that reads a `Week` and nothing else; anything that asks the platform goes through `nfl_provider`.
    """
    return Week(
        league=league,
        roster=roster,
        week=week,
        season="2026",
        projections=projections if projections is not None else {p.player_id: p for p in projected},
        players=players,
        projected=list(projected),
        lineup=current_lineup(league.starting_slots, roster.starter_ids, list(projected)),
        rank=lineup_value,
        rosters=[roster],
        evidence=evidence.gather(lines, "pts_ppr"),
    )
