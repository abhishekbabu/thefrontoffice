"""Tests for the Yahoo basketball provider: `nba/yahoo/provider.py`.

Mostly the context it builds, which is where league rules (add budget, IL
slots, matchup context) actually get encoded.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from support.ai import FakeAI
from support.espn import FakeESPN
from support.nba import (
    DEFAULT_TEAMS,
    FakeForecast,
    FakeNBA,
    FakeSleeperNBA,
    FakeSleeperProjections,
    FakeYahoo,
    FakeYahooAuth,
    box_scores,
    game_log,
    make_player,
    nba_provider,
    toronto,
    yahoo_league,
)
from support.nba import yahoo_team as _yahoo_team
from support.reports import MOCK_NBA_REPORT
from support.stores import (
    FakeAnswers,
    FakeBuilds,
    FakeDayLog,
    FakeGameProjectionLog,
    FakeRankLog,
    FakeUntouchable,
)

from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import week as nba_week
from thefrontoffice.adapters.outbound.competitions.nba.actions import PROVISIONAL
from thefrontoffice.adapters.outbound.competitions.nba.form import PlayerStats, RecentForm, Role, nine_cat
from thefrontoffice.adapters.outbound.competitions.nba.pregame import Kept
from thefrontoffice.adapters.outbound.competitions.nba.prompt import NO_MATCHUP
from thefrontoffice.adapters.outbound.competitions.nba.rules import BLOCKS, CATEGORIES, PACIFIC
from thefrontoffice.adapters.outbound.competitions.nba.week import SleeperNBASchedule
from thefrontoffice.adapters.outbound.competitions.nba.worth import HOT_MINUTES
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import YahooNBAProvider
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.reads import MISSED, ONE_WIN, WIRE_DEPTH
from thefrontoffice.adapters.outbound.competitions.playoffs import PLAYOFFS_COLUMN
from thefrontoffice.adapters.outbound.competitions.tasks import task_lines
from thefrontoffice.adapters.outbound.platforms.espn.errors import ESPNAPIError
from thefrontoffice.adapters.outbound.platforms.espn.types import Athlete, InjuryReport, NewsArticle, ScoreboardGame
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    GameProjection,
    NBAGameLog,
    NBASeason,
    ScheduledGame,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooAPIError, YahooCaptureMissingError
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import PAGE
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    MatchupSide,
    MovedPlayer,
    Pairing,
    Timeframe,
    YahooLeague,
    YahooLine,
    YahooPlayer,
    YahooTeam,
    YahooTransaction,
)
from thefrontoffice.application.forecasting import ForecastEngine
from thefrontoffice.application.planning import plan_moves
from thefrontoffice.application.scouting import ScoutEngine
from thefrontoffice.domain.errors import (
    InvalidRequestError,
    LeagueNotFoundError,
    NotFoundError,
    PlayerNotFoundError,
    TeamNotFoundError,
    UnsupportedError,
)
from thefrontoffice.domain.models import (
    GAMES_COLUMN,
    Action,
    Freshness,
    PlayerQuery,
    ScoutReport,
    Spot,
    Stat,
    TradeProposal,
    WeekAhead,
)
from thefrontoffice.domain.ports import ForecastProvider, MovePlanProvider, OutlookProvider, WireProvider


def _scout(yahoo: FakeYahoo, ai: FakeAI | None = None, nba: FakeNBA | None = None) -> ScoutEngine:
    provider = nba_provider(yahoo, nba=nba)
    return ScoutEngine(provider, key="nba-yahoo", ai=ai or FakeAI(), answers=FakeAnswers(), forecast=None)


def test_follow_up_chat_is_seeded_with_the_report() -> None:
    """Follow-ups must see the analysis without re-sending the whole context."""
    ai = FakeAI()
    _scout(FakeYahoo(), ai=ai).start_analysis("")
    roles = [item["role"] for item in ai.history]
    assert roles == ["user", "model"]
    # The model turn is the report itself, as JSON the follow-up can reason over.
    seeded = ScoutReport.model_validate_json(ai.history[1]["parts"][0])
    assert seeded.model_dump(exclude={"headline"}) == MOCK_NBA_REPORT.model_dump(exclude={"headline"})


def test_follow_up_is_seeded_with_a_briefing_not_the_whole_prompt() -> None:
    """The history is resent on every follow-up, so the prompt's free-agent
    block — over half its volume — must not ride along."""
    ai = FakeAI()
    _scout(_rich_yahoo(), ai=ai).start_analysis("")
    briefing, prompt = ai.history[0]["parts"][0], ai.prompts[0]

    assert len(briefing) < len(prompt) / 2


def test_matchup_is_fetched_once_not_twice() -> None:
    """The context and the dates come from one scoreboard fetch."""
    yahoo = _rich_yahoo()
    _scout(yahoo).start_analysis("")
    assert yahoo.matchup_fetches == 1


def test_missing_team_raises_before_any_ai_call() -> None:
    """A billed Gemini call for a league we do not play in is pure waste."""

    class NoTeam(FakeYahoo):
        def get_user_team(self) -> YahooTeam:
            raise TeamNotFoundError("Some League")

    ai = FakeAI()
    with pytest.raises(TeamNotFoundError):
        _scout(NoTeam(), ai=ai).start_analysis("")
    assert ai.prompts == []


# ── prompt content ──────────────────────────────────────────────────────


def _rich_yahoo(recommended: str = "Mock Player One") -> FakeYahoo:
    """A league with a full roster and several free agents, one of which the
    canned report recommends."""
    roster = [make_player(f"Roster Player {i}", key=f"r{i}") for i in range(10)]
    fas = [make_player(f"Free Agent {i}", key=f"fa{i}") for i in range(8)]
    fas.append(make_player(recommended, key="rec"))
    return FakeYahoo(roster=roster, stat_leaders={"BLK": fas, "REB": fas[:3]})


def _prompt_for(yahoo: FakeYahoo, nba: FakeNBA | None = None) -> str:
    return nba_provider(yahoo, nba=nba).build_context().prompt


def test_prompt_carries_roster_matchup_and_free_agents() -> None:
    yahoo = FakeYahoo(
        roster=[make_player("Roster One", team="LAL")],
        stat_leaders={"BLK": [make_player("Free Agent One", team="BOS", key="fa-1")]},
    )
    prompt = _prompt_for(yahoo)
    assert "Roster One" in prompt
    assert "Free Agent One" in prompt
    assert "BLK: 12 vs 17" in prompt  # FakeYahoo's matchup score


def test_a_free_agents_line_carries_his_figures_without_a_teammate_out() -> None:
    """The model weighs a pickup on what he did while the star sat, not on a guess that he inherits the role."""
    poeltl = make_player("Jakob Poeltl", "C", "TOR", key="poeltl")
    yahoo = FakeYahoo(roster=[make_player("Roster One")], stat_leaders={"REB": [poeltl]})

    context = nba_provider(yahoo, nba=FakeNBA(scores=toronto())).build_context()

    assert "Scottie Barnes" in context.candidate_lines["Jakob Poeltl"]
    assert "Scottie Barnes" not in context.roster_lines["Roster One"]


def test_free_agents_are_annotated_with_the_categories_they_lead() -> None:
    fa = make_player("Multi Cat", key="fa-1")
    yahoo = FakeYahoo(stat_leaders={"BLK": [fa], "REB": [fa]})
    prompt = _prompt_for(yahoo)
    assert "Top in: REB, BLK" in prompt  # in the league's own order


def test_free_agents_appearing_in_several_categories_are_listed_once_and_first() -> None:
    """Most versatile first: a two-category player outranks a one-category one."""
    multi = make_player("Multi Cat", key="multi")
    single = make_player("Single Cat", key="single")
    yahoo = FakeYahoo(stat_leaders={"BLK": [multi, single], "REB": [multi]})
    prompt = _prompt_for(yahoo)
    assert prompt.count("Multi Cat") == 1
    assert prompt.index("Multi Cat") < prompt.index("Single Cat")


def test_the_scout_is_told_who_is_untouchable_and_the_context_names_him() -> None:
    yahoo = FakeYahoo(roster=[make_player("Roster One", key="one"), make_player("Roster Two", key="two")])

    ctx = nba_provider(yahoo, untouchable=FakeUntouchable("one")).build_context()

    assert ctx.untouchable == frozenset({"Roster One"})
    assert "Roster One" in ctx.constraints
    assert "Roster Two" not in ctx.constraints


def test_an_untouched_add_budget_is_all_left() -> None:
    ctx = nba_provider(FakeYahoo(adds_used=0)).build_context()
    assert ctx.headline == [Stat(label="Adds left", value="3 of 3", tone="good")]


def test_add_budget_cannot_go_negative() -> None:
    """Yahoo can report more adds used than the configured weekly limit."""
    ctx = nba_provider(FakeYahoo(adds_used=99)).build_context()
    assert ctx.headline == [Stat(label="Adds left", value="0 of 3", tone="warning")]
    assert "99/3" in ctx.constraints  # what Yahoo reported, still stated
    assert "-96" not in ctx.constraints


def test_schedule_context_lists_teams_by_games_remaining() -> None:
    yahoo = FakeYahoo(
        roster=[make_player("Roster One", team="LAL")],
        stat_leaders={"BLK": [make_player("FA", team="BOS", key="fa")]},
    )
    nba = FakeNBA(games={"LAL": 2, "BOS": 4})
    prompt = _prompt_for(yahoo, nba=nba)
    assert "BOS: 4 games left" in prompt
    assert "LAL: 2 games left" in prompt
    assert prompt.index("BOS: 4") < prompt.index("LAL: 2")  # descending


def test_a_schedule_that_will_not_load_leaves_games_remaining_unknown_rather_than_nought() -> None:
    """Nought games left for every club reads as a week nobody plays, and steers every add."""
    yahoo = FakeYahoo(roster=[make_player("Roster One", team="LAL")])
    games = SleeperNBASchedule(client=FakeSleeperNBA(error=SleeperAPIError("down")), season="2026")

    ctx = nba_provider(yahoo, games=games).build_context()

    assert "G left]" not in ctx.roster_lines["Roster One"]
    assert "LAL:" not in ctx.extra


def test_missing_matchup_dates_leave_games_remaining_uncounted() -> None:
    yahoo = FakeYahoo(roster=[make_player("Roster One", team="LAL")], matchup_dates=None)
    ctx = nba_provider(yahoo, nba=FakeNBA(games={"LAL": 2})).build_context()
    assert "G left]" not in ctx.roster_lines["Roster One"]
    assert "LAL: 2" not in ctx.extra
    assert ctx.situation == NO_MATCHUP


def test_il_players_are_flagged_so_they_are_not_dropped_carelessly() -> None:
    yahoo = FakeYahoo(roster=[make_player("Hurt Star", selected_position="IL", status="O")])
    prompt = _prompt_for(yahoo)
    assert "[IN IL SPOT]" in prompt
    assert "[O]" in prompt


# ── multi-league selection ──────────────────────────────────────────────


def _two_league_provider(auth: FakeYahooAuth | None = None) -> YahooNBAProvider:
    """A login in two leagues, each with its own table, roster and budget, so which was read shows."""
    clients = {
        "1": FakeYahoo(
            teams=[_yahoo_team("League One Side", "t.1", rank=1, wins=1, losses=0, mine=True)],
            roster=[make_player("League One Player", key="p1")],
            adds_used=0,
        ),
        "2": FakeYahoo(
            teams=[_yahoo_team("League Two Side", "t.1", rank=1, wins=1, losses=0, mine=True)],
            roster=[make_player("League Two Player", key="p2")],
            adds_used=3,
        ),
    }
    return YahooNBAProvider(
        auth=auth or FakeYahooAuth([yahoo_league("1", "One"), yahoo_league("2", "Two")]),
        yahoo_for=lambda league: clients[league.league_key],
        form=FakeNBA(),
        games=FakeNBA(),
        sleeper=FakeSleeperProjections(),
        espn=FakeESPN(),
        fallback_weekly_adds=3,
        forecast=FakeForecast(),
        untouchable=FakeUntouchable(),
        builds=FakeBuilds(),
        days=FakeDayLog(),
        projected=FakeGameProjectionLog(),
        freshness=lambda key: Freshness(session="capture"),
        ranks=FakeRankLog(),
    )


def test_every_league_of_the_login_is_listed() -> None:
    leagues = _two_league_provider().list_leagues()

    assert [(r.league_id, r.name, r.detail) for r in leagues] == [("1", "One", "head"), ("2", "Two", "head")]


def test_a_public_league_is_listed_as_one() -> None:
    auth = FakeYahooAuth([replace(yahoo_league("1", "One"), league_type="public"), yahoo_league("2", "Two")])

    assert [r.public for r in _two_league_provider(auth).list_leagues()] == [True, False]


def test_this_seasons_nba_leagues_are_looked_up_once_per_provider() -> None:
    auth = FakeYahooAuth([yahoo_league("1", "One")])
    provider = _two_league_provider(auth)

    provider.list_leagues()
    provider.teams("1")

    assert auth.searches == [("nba", YahooNBAProvider.season_year())]


def test_playing_in_no_nba_league_is_a_clear_error() -> None:
    provider = _two_league_provider(FakeYahooAuth([]))

    with pytest.raises(LeagueNotFoundError):
        provider.list_leagues()


def test_a_specific_league_can_be_selected() -> None:
    """A Yahoo login with several leagues must be able to scout each one."""
    assert [t.name for t in _two_league_provider().teams("2")] == ["League Two Side"]


def test_a_refresh_drops_the_league_it_names_and_no_other() -> None:
    one, two = FakeYahoo(), FakeYahoo()
    provider = YahooNBAProvider(
        auth=FakeYahooAuth([yahoo_league("1", "One"), yahoo_league("2", "Two")]),
        yahoo_for=lambda league: {"1": one, "2": two}[league.league_key],
        form=FakeNBA(),
        games=FakeNBA(),
        sleeper=FakeSleeperProjections(),
        espn=FakeESPN(),
        forecast=FakeForecast(),
        fallback_weekly_adds=3,
        untouchable=FakeUntouchable(),
        builds=FakeBuilds(),
        days=FakeDayLog(),
        projected=FakeGameProjectionLog(),
        freshness=lambda key: Freshness(session="capture"),
        ranks=FakeRankLog(),
    )

    dropped = provider.refresh("2")

    assert (one.forgotten, two.forgotten) == (0, 1)
    assert dropped == 3


@pytest.mark.parametrize(("asked", "read"), [("2", "2"), ("", "1")])
def test_freshness_is_read_for_the_league_named_or_the_first(asked: str, read: str) -> None:
    keys: list[str] = []

    def freshness(key: str) -> Freshness:
        keys.append(key)
        return Freshness(session="ok")

    provider = nba_provider(league=yahoo_league("1", "One"), freshness=freshness)

    assert provider.freshness(asked).session == "ok"
    assert keys == [read]


def test_no_league_id_reads_the_current_league() -> None:
    assert [t.name for t in _two_league_provider().teams("")] == ["League One Side"]


def test_every_view_reads_the_league_it_names_whatever_was_asked_before() -> None:
    """The provider once moved itself to whichever league the last call named,
    so the summary, roster and player views answered from that league instead."""
    provider = _two_league_provider()
    provider.teams("1")

    assert [c.columns["Player"] for c in provider.roster("2")] == ["League Two Player"]
    assert provider.summary("2").headline[-1].value == "0 of 3"
    assert provider.player("2", "p2").name == "League Two Player"

    provider.teams("2")
    assert [c.columns["Player"] for c in provider.roster("1")] == ["League One Player"]
    assert provider.summary("1").headline[-1].value == "3 of 3"


def test_selecting_an_unknown_league_raises() -> None:
    with pytest.raises(LeagueNotFoundError):
        nba_provider().schedule("999")


def _form(played: int = 15, **stats: float) -> PlayerStats:
    """`played` identical games, run through the real nine-category line."""
    games = [NBAGameLog(player_id="p", date=f"2026-01-{i + 1:02d}", opponent="BOS", stats=stats) for i in range(played)]
    return PlayerStats(recent=RecentForm(games=played, line=nine_cat(games)))


# ── projections ─────────────────────────────────────────────────────────


def _game(name: str, day: str, **stats: float) -> Any:
    from thefrontoffice.adapters.outbound.platforms.sleeper.types import GameProjection

    base = {
        "pts": 25.0,
        "reb": 10.0,
        "ast": 5.0,
        "stl": 1.0,
        "blk": 1.0,
        "to": 2.0,
        "tpm": 2.0,
        "fgm": 9.0,
        "fga": 18.0,
        "ftm": 5.0,
        "fta": 6.0,
    }
    base.update(stats)
    return GameProjection(player_id=name, name=name, team="LAL", opponent="BOS", date=day, stats=base)


def _provider_with(sleeper: Any, yahoo: FakeYahoo | None = None) -> Any:
    return nba_provider(yahoo or _rich_yahoo(), sleeper=sleeper)


def test_projected_totals_are_attached_to_players() -> None:
    """Projected totals for the matchup period, beside recent form."""
    sleeper = FakeSleeperProjections([_game("Roster Player 0", "2026-02-10")])
    ctx = _provider_with(sleeper).build_context()
    assert "PROJ 1G" in ctx.roster_lines["Roster Player 0"]
    assert "25.0p" in ctx.roster_lines["Roster Player 0"]


def test_only_games_inside_the_matchup_period_are_counted() -> None:
    """FakeYahoo's window is 2026-02-09..15."""
    sleeper = FakeSleeperProjections(
        [
            _game("Roster Player 0", "2026-02-10"),
            _game("Roster Player 0", "2026-02-28"),  # outside
        ]
    )
    ctx = _provider_with(sleeper).build_context()
    assert "PROJ 1G" in ctx.roster_lines["Roster Player 0"]


def test_out_of_season_falls_back_to_recent_form() -> None:
    """Sleeper publishes no NBA projections before opening night."""
    ctx = _provider_with(FakeSleeperProjections([])).build_context()
    assert not any("PROJ" in line for line in ctx.roster_lines.values())


def test_a_projection_failure_does_not_lose_the_report() -> None:
    from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError

    sleeper = FakeSleeperProjections(error=SleeperAPIError("429"))
    ctx = _provider_with(sleeper).build_context()
    assert set(ctx.roster_lines) == {f"Roster Player {i}" for i in range(10)}  # everything else still built
    assert not any("PROJ" in line for line in ctx.roster_lines.values())


def test_the_next_week_is_tried_when_the_current_one_is_empty() -> None:
    """A matchup period can straddle two Sleeper weeks."""
    sleeper_state_week = 12

    class Straddling(FakeSleeperProjections):
        def get_nba_state(self) -> Any:
            from thefrontoffice.adapters.outbound.platforms.sleeper.types import SeasonState

            return SeasonState(week=sleeper_state_week, season="2026", season_type="regular")

    straddling = Straddling([_game("Roster Player 0", "2026-02-10")], week=13)
    ctx = _provider_with(straddling).build_context()
    assert "PROJ 1G" in ctx.roster_lines["Roster Player 0"]


# ── the league table ────────────────────────────────────────────────────


def test_a_record_includes_ties_only_where_there_are_any() -> None:
    standings = nba_provider(FakeYahoo()).schedule("").standings

    assert standings[0].record == "5-1"
    assert standings[1].record == "4-2-1"


def test_the_season_is_headed_by_your_record_and_place() -> None:
    headline = {stat.label: stat.value for stat in nba_provider(FakeYahoo()).schedule("").headline}

    assert headline == {"Record": "4-2-1", "Place": "2nd of 2"}


def test_without_your_row_in_the_table_the_season_has_no_figures_to_head_it() -> None:
    yahoo = FakeYahoo(teams=[_yahoo_team("Theirs", "t.2", rank=1, wins=1, losses=0)])

    assert nba_provider(yahoo).schedule("").headline == []


def test_the_season_runs_every_week_from_the_scoreboards_with_the_bracket_named() -> None:
    league = replace(yahoo_league(), start_week=1, end_week=21)

    season = nba_provider(FakeYahoo(), league=league).schedule(league.league_key).season

    assert [row.label for row in season] == [f"Week {week}" for week in range(1, 22)]
    assert [row.week for row in season] == list(range(1, 22))
    assert {row.opponent for row in season} == {"Their Team"}
    assert season[0].detail == "5-1"
    assert [row.detail for row in season[18:]] == ["Quarterfinals", "Semifinals", "Final"]
    assert [row.label for row in season if row.is_current] == ["Week 5"]


# ── the playoff race ────────────────────────────────────────────────────


def test_the_race_is_the_table_and_every_head_to_head_from_the_scoreboards_up_to_the_playoffs() -> None:
    league = replace(yahoo_league(scoring_type=ONE_WIN), start_week=1, end_week=21)

    race = nba_provider(FakeYahoo(), league=league).race(league.league_key)

    assert race is not None
    assert [f.week for f in race.fixtures] == list(range(5, 19))
    assert {(f.home, f.away) for f in race.fixtures} == {("t.1", "t.2")}
    assert {t.team_id: (t.wins, t.ties, t.points_for) for t in race.teams} == {
        "t.2": (5, 0, 812.0),
        "t.1": (4, 1, 790.0),
    }
    assert (race.spots, race.byes, race.per_fixture, race.draws, race.mine) == (6, 2, 1, True, "t.1")


def test_a_league_counting_every_category_hands_out_one_result_a_category() -> None:
    league = replace(yahoo_league(scoring_type="head"), start_week=1, end_week=21)

    race = nba_provider(FakeYahoo(), league=league).race(league.league_key)

    assert race is not None and race.per_fixture == len(CATEGORIES)


def test_a_points_league_settles_a_level_record_on_points() -> None:
    league = replace(yahoo_league(scoring_type="headpoint"), start_week=1, end_week=21)

    race = nba_provider(FakeYahoo(), league=league).race(league.league_key)

    assert race is not None and (race.draws, race.tiebreak) == (False, "points")


def test_there_is_no_race_once_the_playoffs_start() -> None:
    league = replace(yahoo_league(), current_week=19, start_week=1, end_week=21)

    assert nba_provider(FakeYahoo(), league=league).race(league.league_key) is None


def test_the_schedule_carries_the_leagues_moves_lately_yours_marked() -> None:
    yahoo = FakeYahoo()
    dropped = MovedPlayer("478.p.1", "Jaxson Hayes", "C", "UTA", kind="drop", source="My Team", destination="waivers")
    yahoo.moves = [YahooTransaction(kind="drop", timestamp=int(datetime.now(UTC).timestamp()), players=(dropped,))]

    [row] = nba_provider(yahoo).schedule("").activity

    assert (row.what, row.who, row.detail, row.is_mine) == ("Drop", "My Team", "-Jaxson Hayes", True)


def test_the_move_log_is_every_move_this_season_oldest_first_with_every_team() -> None:
    yahoo = FakeYahoo()
    added = MovedPlayer(
        "478.p.1",
        "Jaxson Hayes",
        "C",
        "UTA",
        kind="add",
        source="waivers",
        destination="Their Team",
        destination_key="t.2",
    )
    dropped = MovedPlayer("478.p.2", "Brook Lopez", "C", "LAC", kind="drop", source="My Team", destination="waivers")
    forced = MovedPlayer("478.p.3", "Kris Dunn", "PG", "LAC", kind="add", source="freeagents", destination="Their Team")
    yahoo.moves = [
        YahooTransaction(kind="add", timestamp=1_795_000_000, players=(added,), bid="7"),
        YahooTransaction(kind="drop", timestamp=1_700_000_000, players=(dropped,)),
        YahooTransaction(kind="commish", timestamp=1_795_000_001, players=(forced,)),
    ]

    log = nba_provider(yahoo).move_log("")

    assert [row.what for row in log.moves] == ["Drop", "Waiver"]
    assert (log.moves[1].bid_value, log.moves[1].at) == (7, datetime.fromtimestamp(1_795_000_000, UTC))
    assert [m.team_id for m in log.moves[1].moves] == ["t.2"]
    assert log.weeks == 5
    assert {(t.team_id, t.name, t.is_mine) for t in log.teams} == {
        ("t.1", "My Team", True),
        ("t.2", "Their Team", False),
    }


def test_the_schedule_marks_the_moves_of_the_team_you_play_this_week() -> None:
    yahoo = FakeYahoo()
    now = int(datetime.now(UTC).timestamp())
    theirs = MovedPlayer("478.p.1", "Jaxson Hayes", "C", "UTA", kind="drop", source="Their Team", destination="waivers")
    other = MovedPlayer("478.p.2", "Brook Lopez", "C", "LAC", kind="drop", source="Rival", destination="waivers")
    yahoo.moves = [
        YahooTransaction(kind="drop", timestamp=now, players=(theirs,)),
        YahooTransaction(kind="drop", timestamp=now - 1, players=(other,)),
    ]

    rows = nba_provider(yahoo).schedule("").activity

    assert [(row.who, row.is_opponent) for row in rows] == [("Their Team", True), ("Rival", False)]


def _waiting_claim(player_key: str, name: str) -> YahooTransaction:
    added = MovedPlayer(player_key, name, "C", "UTA", kind="add", source="waivers", destination="team")
    return YahooTransaction(kind="waiver", timestamp=0, players=(added,), clears=date(2026, 11, 25))


def test_your_waiting_claims_lead_the_activity_as_pending_rows() -> None:
    yahoo = FakeYahoo()
    dropped = MovedPlayer("478.p.1", "Jaxson Hayes", "C", "UTA", kind="drop", source="Rival", destination="waivers")
    yahoo.moves = [YahooTransaction(kind="drop", timestamp=int(datetime.now(UTC).timestamp()), players=(dropped,))]
    yahoo.waiting = [_waiting_claim("478.p.2", "Brook Lopez")]

    waiting, done = nba_provider(yahoo).schedule("").activity

    assert (waiting.what, waiting.when, waiting.who, waiting.is_mine) == ("Pending claim", "25 Nov", "My Team", True)
    assert "Brook Lopez" in waiting.detail
    assert (done.what, done.is_mine) == ("Drop", False)


def test_waiting_claims_that_will_not_load_leave_the_leagues_moves_standing() -> None:
    yahoo = FakeYahoo()
    yahoo.waiting_error = YahooAPIError("down")

    assert nba_provider(yahoo).schedule("").activity == []


def test_moves_that_will_not_load_leave_the_table_standing() -> None:
    yahoo = FakeYahoo()
    yahoo.moves_error = YahooAPIError("down")

    schedule = nba_provider(yahoo).schedule("")

    assert (schedule.activity, len(schedule.standings)) == ([], 2)


def test_between_seasons_there_is_a_table_and_no_weeks() -> None:
    league = replace(yahoo_league(), current_week=None)

    schedule = nba_provider(FakeYahoo(), league=league).schedule(league.league_key)

    assert (len(schedule.standings), schedule.season) == (2, [])


def test_a_matchup_without_the_table_shows_both_sides_without_records() -> None:
    yahoo = FakeYahoo(roster=[make_player("Mine One", selected_position="PG")])
    yahoo.standings_error = YahooCaptureMissingError("no standings")

    summary = nba_provider(yahoo).summary("")

    assert summary.mine is not None and summary.opponent is not None
    assert (summary.mine.record, summary.opponent.record) == ("", "")
    assert [s.player for s in summary.mine.lineup] == ["Mine One"]


def test_the_teams_list_says_each_teams_record_from_the_table() -> None:
    refs = nba_provider(FakeYahoo()).teams("")

    assert {ref.name: ref.detail for ref in refs} == {"My Team": "4-2-1", "Their Team": "5-1"}


def test_a_sync_without_the_table_asks_for_the_sync_rather_than_showing_none() -> None:
    yahoo = FakeYahoo()
    yahoo.standings_error = YahooCaptureMissingError("no standings")

    with pytest.raises(YahooCaptureMissingError):
        nba_provider(yahoo).schedule("")


def test_the_teams_list_puts_you_first() -> None:
    """Yours sorts last by name here, so only the is-mine rule can put it first."""
    yahoo = FakeYahoo(
        teams=[
            _yahoo_team("Aardvarks", "t.2", rank=1, wins=5, losses=1),
            _yahoo_team("Zebras", "t.1", rank=2, wins=4, losses=2, mine=True),
        ]
    )

    teams = nba_provider(yahoo).teams("")

    assert [(t.name, t.is_mine) for t in teams] == [("Zebras", True), ("Aardvarks", False)]


def test_another_managers_roster_comes_back_in_your_own_columns() -> None:
    yahoo = FakeYahoo()

    mine = nba_provider(yahoo).roster("")
    theirs = nba_provider(yahoo).roster_of("", "t.2")

    assert set(theirs[0].columns) == set(mine[0].columns)


def test_a_hot_run_over_his_season_and_his_last_is_a_price_to_sell_on_his_row() -> None:
    """Thirty a game over his last five, twenty a game this season and last: a streak, not his level."""
    yahoo = FakeYahoo(roster=[make_player("Mine One", key="m1")], weights=WEIGHTS)
    run = [NBAGameLog(player_id="p", date=f"2026-11-{d:02d}", opponent="BOS", stats={"pts": 30.0}) for d in range(5)]
    nba = FakeNBA(logs={"Mine One": run})
    for season, games in (("2026", 20), ("2025", 70)):
        totals = {"pts": 20.0 * games}
        nba.seasons[("Mine One", season)] = NBASeason(
            player_id="p", season=season, games=games, minutes=0.0, totals=totals
        )

    [row] = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).roster("")

    assert row.market is not None
    assert (row.market.call, row.market.recent, row.market.season, row.market.prior) == ("sell_high", 30.0, 20.0, 20.0)


def _hot(name: str, run: float = 30.0) -> FakeNBA:
    """`name` scoring `run` points over his last five, against twenty a game this season and last."""
    logs = [NBAGameLog(player_id="p", date=f"2026-11-{d:02d}", opponent="BOS", stats={"pts": run}) for d in range(5)]
    nba = FakeNBA(logs={name: logs})
    for season, games in (("2026", 20), ("2025", 70)):
        nba.seasons[(name, season)] = NBASeason(
            player_id="p", season=season, games=games, minutes=0.0, totals={"pts": 20.0 * games}
        )
    return nba


def test_his_drawer_makes_the_call_his_row_does() -> None:
    yahoo = FakeYahoo(roster=[make_player("Mine One", key="m1")], weights=WEIGHTS)
    provider = nba_provider(yahoo, nba=_hot("Mine One"), league=POINTS_LEAGUE)

    [row] = provider.roster("")
    detail = provider.player("", "m1")

    assert detail.market is not None and detail.market == row.market
    assert detail.market.call == "sell_high"


def test_a_category_drawer_reads_his_value_across_his_owners_roster() -> None:
    held = replace(make_player("Mine One", key="m1"), owner="My Team")
    yahoo = FakeYahoo(roster=[held, make_player("Mine Two", key="m2")])
    nba = _hot("Mine One")
    for season, games in (("2026", 20), ("2025", 70)):
        nba.seasons[("Mine Two", season)] = NBASeason(
            player_id="q", season=season, games=games, minutes=0.0, totals={"pts": 10.0 * games}
        )
    provider = nba_provider(yahoo, nba=nba)

    [row] = [r for r in provider.roster("") if r.player_id == "m1"]
    detail = provider.player("", "m1")

    assert detail.market is not None and detail.market.measure == "value"
    assert detail.market == row.market


def test_a_build_punting_the_category_his_run_is_in_takes_the_call_off_it() -> None:
    """His hot run is all points: punting PTS, his last five are worth what his season is, so no price to sell."""
    held = replace(make_player("Mine One", key="m1"), owner="My Team")
    yahoo = FakeYahoo(roster=[held, make_player("Mine Two", key="m2")])
    nba = _hot("Mine One")
    for season, games in (("2026", 20), ("2025", 70)):
        nba.seasons[("Mine Two", season)] = NBASeason(
            player_id="q", season=season, games=games, minutes=0.0, totals={"pts": 10.0 * games}
        )

    def call(builds: FakeBuilds) -> str | None:
        [row] = [r for r in nba_provider(yahoo, nba=nba, builds=builds).roster("") if r.player_id == "m1"]
        return row.market.call if row.market else None

    assert call(FakeBuilds()) == "sell_high"
    assert call(FakeBuilds("PTS")) != "sell_high"


def test_a_build_reweighs_the_wires_value_without_the_punted_categories() -> None:
    """A scorer and a rebounder: punting PTS takes the scorer's value with it, and the rebounder leads the wire."""
    scorer, rebounder = make_player("Scorer", key="s1"), make_player("Rebounder", key="r1")
    nba = FakeNBA(
        stats={
            "Scorer": _form(pts=30.0, reb=2.0),
            "Rebounder": _form(pts=6.0, reb=12.0),
        }
    )

    def order(builds: FakeBuilds) -> list[str]:
        yahoo = FakeYahoo(available=[scorer, rebounder])
        page = nba_provider(yahoo, nba=nba, builds=builds).free_agents("", PlayerQuery())
        return [card.player_id for card in page.players]

    assert order(FakeBuilds("PTS"))[0] == "r1"
    assert order(FakeBuilds("REB"))[0] == "s1"


def test_a_player_nobody_holds_has_no_call_in_his_drawer() -> None:
    waiting = make_player("Waiting One", key="w1", waiver_date=date(2026, 12, 7))
    yahoo = FakeYahoo(roster=[waiting], weights=WEIGHTS)

    assert nba_provider(yahoo, nba=_hot("Waiting One"), league=POINTS_LEAGUE).player("", "w1").market is None


def test_a_held_drawer_whose_owner_is_not_in_the_league_has_no_call() -> None:
    held = replace(make_player("Mine One", key="m1"), owner="Gone Team")

    assert nba_provider(FakeYahoo(roster=[held]), nba=_hot("Mine One")).player("", "m1").market is None


def test_a_drawer_whose_owners_roster_will_not_load_has_no_call() -> None:
    held = replace(make_player("Mine One", key="m1"), owner="My Team")
    yahoo = FakeYahoo(roster=[held])
    provider = nba_provider(yahoo, nba=_hot("Mine One"))
    yahoo.roster_error = YahooAPIError("down")

    assert provider.player("", "m1").market is None


def test_an_unknown_team_is_refused() -> None:
    with pytest.raises(TeamNotFoundError):
        nba_provider(FakeYahoo()).roster_of("", "t.99")


def test_available_players_have_no_lineup_column() -> None:
    """Somebody on the wire is not in a lineup of yours."""
    assert "Slot" not in nba_provider(FakeYahoo()).free_agents("", PlayerQuery()).players[0].columns


def test_a_list_of_available_players_yahoo_does_not_offer_is_refused() -> None:
    with pytest.raises(InvalidRequestError):
        nba_provider(FakeYahoo()).free_agents("", PlayerQuery(view="Trending"))


def test_available_players_carry_the_same_form_columns_as_a_roster() -> None:
    agents = nba_provider(FakeYahoo()).free_agents("", PlayerQuery()).players

    assert {"Player", "Pos", "Team", "PTS", "REB", "AST", "Status"} <= set(agents[0].columns)


def test_the_wire_is_read_300_deep_by_season_and_100_by_the_last_week() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS)  # a points league reads no value, so the wire is read once, deep

    nba_provider(yahoo, league=POINTS_LEAGUE).free_agents("", PlayerQuery())

    assert yahoo.wire_depths == {Timeframe.SEASON: 300, Timeframe.LAST_WEEK: 100}


def test_the_weeks_risers_sit_beside_the_seasons_best_each_once() -> None:
    """Season rank alone buried a player who had just stepped into a role."""
    season = [make_player("Season One"), make_player("Season Two"), make_player("Season Three")]
    risers = [make_player("Riser"), make_player("Season Two")]

    agents = nba_provider(FakeYahoo(available=season, risers=risers)).free_agents("", PlayerQuery()).players

    assert [card.columns["Player"] for card in agents] == ["Season One", "Riser", "Season Two", "Season Three"]


def test_a_riser_is_in_the_points_scouts_pool() -> None:
    form = FakeNBA(stats={"Riser": _form(pts=30)})
    yahoo = FakeYahoo(weights=WEIGHTS, available=[], risers=[make_player("Riser")])

    assert list(_points(yahoo, form).build_context().candidate_lines) == ["Riser"]


def test_a_player_is_found_by_name_rostered_or_not() -> None:
    found = [
        make_player("Cam Johnson", "SF", "DEN", key="466.p.1"),
        make_player("Cameron Payne", "PG", "", key="466.p.2"),
    ]
    yahoo = FakeYahoo(search_results={"cam": found})

    refs = nba_provider(yahoo).search_players("", " cam ", limit=1)

    assert [(r.player_id, r.name, r.detail) for r in refs] == [("466.p.1", "Cam Johnson", "SF · DEN")]


def test_a_player_found_on_waivers_says_when_he_clears_them() -> None:
    waiting = make_player("Brook Lopez", "C", "LAC", key="466.p.3", waiver_date=date(2026, 11, 25))
    yahoo = FakeYahoo(search_results={"lopez": [waiting]})

    [ref] = nba_provider(yahoo).search_players("", "lopez")

    assert "25 Nov" in ref.detail


def test_a_search_of_one_letter_asks_yahoo_nothing() -> None:
    yahoo = FakeYahoo(search_results={"c": [make_player("Cam Johnson")]})

    assert nba_provider(yahoo).search_players("", " c ") == []


def test_a_team_link_is_built_from_the_two_numbers_in_its_key() -> None:
    """A team key is `nba.l.<league>.t.<team>` and the URL wants the numbers."""
    teams = {
        t.name: t.url
        for t in nba_provider(
            FakeYahoo(teams=[_yahoo_team("Theirs", "nba.l.123.t.4", rank=1, wins=1, losses=0)])
        ).teams("")
    }

    assert teams["Theirs"] == "https://basketball.fantasysports.yahoo.com/nba/123/4"


def test_a_league_link_is_built_from_the_number_in_its_key() -> None:
    """The key `428.l.12345` is not a path Yahoo serves; its number is."""
    [league] = _two_league_provider(FakeYahooAuth([yahoo_league("428.l.12345", "One")])).list_leagues()

    assert league.url == "https://basketball.fantasysports.yahoo.com/nba/12345"


def test_a_key_in_an_unexpected_shape_yields_no_link_rather_than_a_broken_one() -> None:
    teams = nba_provider(FakeYahoo(teams=[_yahoo_team("Odd", "something-else", rank=1, wins=1, losses=0)])).teams("")

    assert [(t.name, t.url) for t in teams] == [("Odd", "")]


# ── the injured list ────────────────────────────────────────────────────


def _il_roster(status: str) -> FakeYahoo:
    return FakeYahoo(
        roster=[
            make_player("Starter", selected_position="PF"),
            make_player("Back Again", key="p.9", selected_position="IL", status=status),
        ]
    )


def test_a_player_the_il_slot_no_longer_takes_is_the_first_thing_to_do() -> None:
    actions = nba_provider(_il_roster("")).summary("").actions

    assert actions is not None
    [item] = actions
    assert (item.title, item.urgency, item.player_id, item.key) == (
        "Move Back Again off IL",
        "now",
        "p.9",
        "il:p.9:ACTIVE",
    )
    assert "cleared to play" in item.reason


@pytest.mark.parametrize("status", ["INJ", "O"])
def test_a_player_still_out_on_il_is_nothing_to_do(status: str) -> None:
    """With nothing computed there is no list, rather than an empty one saying there is nothing to do."""
    assert nba_provider(_il_roster(status)).summary("").actions is None


def test_the_il_item_is_judged_and_the_model_told_adds_are_held() -> None:
    context = nba_provider(_il_roster("GTD")).build_context()

    assert [task.key for task in context.tasks] == ["il:p.9:GTD"]
    assert "Back Again is listed GTD" in context.prompt


def test_a_kept_move_can_name_only_your_roster_or_the_players_still_free() -> None:
    """Someone else claiming a free agent since makes a kept add of him no move at all."""
    context = nba_provider(FakeYahoo(stat_leaders={"PTS": [make_player("Waiver One")]})).build_context()

    assert context.movable == frozenset({"Roster One", "Waiver One"})


# ── the week, and paging through the season ─────────────────────────────


def _today(
    slate: list[ScheduledGame], today: date | None = date(2026, 2, 11), espn: FakeESPN | None = None
) -> dict[str, Spot]:
    """Every row of the week being played, by player, on a day of FakeYahoo's 9-15 Feb window."""
    yahoo = FakeYahoo(
        roster=[
            make_player("Plays Home", team="LAL", selected_position="PG"),
            make_player("Plays Away", team="BOS", selected_position="SG"),
            make_player("Sits Today", team="DEN", selected_position="C"),
            make_player("On The Bench", team="BOS", selected_position="BN"),
        ]
    )
    summary = nba_provider(yahoo, nba=FakeNBA(slate=slate, today=today), espn=espn).summary("")
    assert summary.mine is not None
    return {s.player: s for s in (*summary.mine.lineup, *summary.mine.bench)}


def test_each_row_of_the_week_being_played_says_whether_he_plays_today() -> None:
    """A lineup is set day by day: a starter with no game today scores nothing until he is swapped out."""
    rows = _today(
        [
            ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="pre_game"),
            ScheduledGame(week=0, date="2026-02-12", home="DEN", away="MIA"),
        ]
    )

    assert rows["Plays Home"].today == "vs BOS today"
    assert rows["Plays Away"].today == "@ LAL today"
    assert rows["On The Bench"].today == "@ LAL today"
    assert rows["Sits Today"].today == "no game today"
    assert [name for name, row in rows.items() if row.idle] == ["Sits Today"]


def test_a_game_under_way_or_over_says_so_rather_than_today() -> None:
    rows = _today(
        [
            ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="in_game"),
            ScheduledGame(week=0, date="2026-02-11", home="DEN", away="MIA", status="complete"),
        ]
    )

    assert rows["Plays Home"].today == "vs BOS live"
    assert rows["Sits Today"].today == "vs MIA final"
    assert not any(row.idle for row in rows.values())


@pytest.mark.parametrize(
    "today",
    [
        None,  # the schedule would not load: unknown, which is not a day nobody plays
        date(2026, 2, 20),  # a day outside the week shown
    ],
)
def test_no_row_claims_a_day_off_it_cannot_know(today: date | None) -> None:
    rows = _today([ScheduledGame(week=0, date="2026-02-20", home="LAL", away="BOS")], today)

    assert not any(row.today or row.idle for row in rows.values())


TIP_OFF = datetime(2026, 2, 12, 3, 30, tzinfo=UTC)


def test_a_game_still_to_come_carries_its_tip_off_from_espns_scoreboard() -> None:
    """Sleeper says the day; ESPN says the hour."""
    espn = FakeESPN(
        scoreboard=[
            ScoreboardGame(home="LAL", away="BOS", state="pre", kickoff=TIP_OFF),
            ScoreboardGame(home="DEN", away="MIA", state="in", kickoff=TIP_OFF),
        ]
    )
    rows = _today(
        [
            ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="pre_game"),
            ScheduledGame(week=0, date="2026-02-11", home="DEN", away="MIA", status="in_game"),
        ],
        espn=espn,
    )

    assert set(espn.days_asked) == {date(2026, 2, 11)}
    assert rows["Plays Home"].kickoff == TIP_OFF
    assert rows["On The Bench"].kickoff == TIP_OFF
    assert rows["Sits Today"].kickoff is None  # under way: the row is about the game now


def test_tip_off_times_are_left_out_rather_than_failing_the_week_when_espn_will_not_load() -> None:
    rows = _today(
        [ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="pre_game")],
        espn=FakeESPN(scoreboard_error=ESPNAPIError("down")),
    )

    assert rows["Plays Home"].today == "vs BOS today"
    assert not any(row.kickoff for row in rows.values())


LIVE_DAY = [
    ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="in_game"),
    ScheduledGame(week=0, date="2026-02-11", home="DEN", away="MIA", status="pre_game"),
]
"""Today: LAL and BOS under way, DEN still to tip off."""


def _played_today(yahoo: FakeYahoo, league: YahooLeague | None = None) -> tuple[dict[str, Spot], dict[str, Spot]]:
    """Both sides' rows on `LIVE_DAY`, by player."""
    yahoo.roster_players = [
        make_player("Plays Home", team="LAL", selected_position="PG"),
        make_player("Sits Today", team="DEN", selected_position="C"),
        make_player("On The Bench", team="BOS", selected_position="BN"),
    ]
    yahoo.others["t.2"] = [make_player("Theirs Live", team="BOS", selected_position="SG")]
    summary = nba_provider(yahoo, nba=FakeNBA(slate=LIVE_DAY, today=date(2026, 2, 11)), league=league).summary("")
    assert summary.mine is not None and summary.opponent is not None
    mine = {s.player: s for s in (*summary.mine.lineup, *summary.mine.bench)}
    return mine, {s.player: s for s in summary.opponent.lineup}


def test_a_game_under_way_shows_what_each_side_has_done_in_it_category_by_category() -> None:
    """His line today in the league's categories, beside his week; nothing for a game still to come."""
    yahoo = FakeYahoo()
    yahoo.today_lines = {
        "t.1": [
            make_player("Plays Home", team="LAL", stats={"12": "25", "15": "6"}),
            make_player("On The Bench", team="BOS", stats={"12": "-", "15": "-"}),
            make_player("Sits Today", team="DEN", stats={"12": "-"}),
        ],
        "t.2": [make_player("Theirs Live", team="BOS", stats={"12": "9"})],
    }

    mine, theirs = _played_today(yahoo)

    figures = {stat.label: stat.value for stat in mine["Plays Home"].line}
    assert (figures["PTS"], figures["REB"]) == ("25", "6")
    assert len(mine["Plays Home"].line) == len(CATEGORIES)  # every category the league scores
    assert {stat.label: stat.value for stat in theirs["Theirs Live"].line}["PTS"] == "9"
    assert mine["On The Bench"].line == []  # on the floor, nothing yet
    assert mine["Sits Today"].line == []  # still to tip off
    assert yahoo.days_read == [date(2026, 2, 11)]


def test_a_game_under_way_in_a_points_league_shows_his_points_live_beside_his_week() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS)
    yahoo.today_lines = {
        "t.1": [
            make_player("Plays Home", team="LAL", points="31.50", stats={"12": "20"}),
            # Yahoo totals a game he never checked into as nought: no score, rather than a zero he did not earn.
            make_player("On The Bench", team="BOS", points="0", stats={"12": "-"}),
        ]
    }

    mine, _ = _played_today(yahoo, POINTS_LEAGUE)

    row = mine["Plays Home"]
    assert (row.scored, row.scoring, row.line) == ("31.5", "live", [])
    assert row.projection == row.value
    assert mine["Sits Today"].scoring is None
    assert mine["On The Bench"].scoring is None


def test_todays_lines_are_left_out_rather_than_failing_the_week_when_yahoo_will_not_give_them() -> None:
    yahoo = FakeYahoo()
    yahoo.today_error = YahooAPIError("down")

    mine, _ = _played_today(yahoo)

    assert mine["Plays Home"].today == "vs BOS live"
    assert not any(row.line for row in mine.values())


def test_a_week_not_being_played_reads_no_days_lines() -> None:
    yahoo = FakeYahoo()

    nba_provider(yahoo, nba=FakeNBA(slate=LIVE_DAY, today=date(2026, 2, 20))).summary("")

    assert yahoo.days_read == []


def test_a_day_the_nba_rests_leaves_every_starter_without_a_game() -> None:
    """Thanksgiving, the All-Star break: nobody plays, which the rows say rather than leaving it unsaid."""
    rows = _today([ScheduledGame(week=0, date="2026-02-12", home="LAL", away="BOS")])

    assert all(row.idle and row.today == "no game today" for row in rows.values())


def test_the_week_being_played_shows_its_categories_and_both_rosters() -> None:
    yahoo = FakeYahoo(roster=[make_player("Mine One", selected_position="PG")])
    summary = nba_provider(yahoo).summary("")

    assert len(summary.categories) == len(CATEGORIES)  # every category the league scores, recorded or not
    assert [(line.name, line.lead) for line in summary.categories if line.lead] == [("BLK", "theirs")]
    assert summary.mine is not None and summary.opponent is not None
    assert [s.player for s in summary.mine.lineup] == ["Mine One"]
    assert [s.player for s in summary.opponent.lineup] == ["Their Team One"]
    assert (summary.mine.record, summary.opponent.record) == ("4-2-1", "5-1")
    labels = {stat.label: stat.value for stat in summary.headline}
    assert labels["Adds left"] == "3 of 3"
    assert labels["Categories"] == "0-1-0"
    assert summary.weeks is not None and summary.weeks.week == summary.weeks.current == 5


def test_the_week_spans_the_season_the_league_carries() -> None:
    league = replace(yahoo_league(), start_week=1, end_week=21)
    weeks = nba_provider(FakeYahoo(), league=league).summary("").weeks

    assert weeks is not None and (weeks.first, weeks.last) == (1, 21)


def test_a_week_played_shows_both_rosters_as_they_ended_it_with_each_line() -> None:
    """Today's roster did not play week 3: the one Yahoo kept for that week did, and his line is that week's."""
    yahoo = FakeYahoo(roster=[make_player("Today Only", selected_position="PG")])
    yahoo.week_stats[3] = ({BLOCKS.yahoo_stat: "30"}, {BLOCKS.yahoo_stat: "21"})
    yahoo.winners[3] = "t.1"
    yahoo.played["t.1"] = [
        make_player("Then Starter", selected_position="C", status="O", stats={BLOCKS.yahoo_stat: "9", "12": "143"}),
        make_player("Then Hurt", selected_position="IL", stats={BLOCKS.yahoo_stat: "-", "12": "-"}),
    ]
    week = nba_provider(yahoo).week_of("", 3)

    assert [line.lead for line in week.categories if line.lead] == ["mine"]
    assert week.actions is None
    assert week.mine is not None and week.opponent is not None
    assert [(s.player, s.value, s.tone) for s in week.mine.lineup] == [("Then Starter", "", "neutral")]
    figures = {s.label: s.value for s in week.mine.lineup[0].line}
    assert (figures["PTS"], figures["BLK"]) == ("143", "9")
    assert [s.player for s in week.mine.reserve] == ["Then Hurt"]
    assert "no games" in week.mine.reserve[0].detail
    assert [s.player for s in week.opponent.lineup] == ["t.2 One"]
    assert {s.label: s.value for s in week.headline}["Result"] == "Won"
    assert week.result is not None and (week.result.outcome, week.result.won, week.result.margin) == ("won", 1, None)
    assert week.weeks is not None and (week.weeks.week, week.weeks.current) == (3, 5)


def test_a_week_played_shows_each_teams_record_as_it_stood_once_that_week_was_settled() -> None:
    """The table says today's 4-2-1; in a league won on the week, each side was 1-1 after week 2."""
    yahoo = FakeYahoo()
    yahoo.winners.update({1: "t.1", 2: "t.2", 3: "t.1"})

    week = nba_provider(yahoo, league=yahoo_league(scoring_type="headone")).week_of("", 2)

    assert week.mine is not None and week.opponent is not None
    assert (week.mine.record, week.opponent.record) == ("1-1", "1-1")


def test_the_week_being_played_shows_todays_records() -> None:
    yahoo = FakeYahoo()
    yahoo.winners.update({1: "t.1"})

    week = nba_provider(yahoo).summary("")

    assert week.mine is not None and week.mine.record == "4-2-1"


@pytest.mark.parametrize(("winner", "said"), [("t.2", "Lost"), ("", "Tied")])
def test_a_week_settled_says_how_it_ended(winner: str, said: str) -> None:
    yahoo = FakeYahoo()
    yahoo.winners[4] = winner

    week = nba_provider(yahoo).week_of("", 4)

    assert {s.label: s.value for s in week.headline}["Result"] == said
    assert week.result is not None and week.result.outcome == {"Lost": "lost", "Tied": "drawn"}[said]


def test_the_week_being_played_has_no_result() -> None:
    assert nba_provider(FakeYahoo()).summary("").result is None


def test_a_week_to_come_shows_both_rosters_as_they_stand() -> None:
    yahoo = FakeYahoo(roster=[make_player("Mine One", selected_position="PG")])
    yahoo.week_stats[6] = ({BLOCKS.yahoo_stat: "-"}, {BLOCKS.yahoo_stat: "-"})
    week = nba_provider(yahoo, league=replace(yahoo_league(), end_week=21)).week_of("", 6)

    assert week.mine is not None and [s.player for s in week.mine.lineup] == ["Mine One"]
    assert week.mine.points == ""  # nothing recorded yet: no 0-0-0
    assert [stat.label for stat in week.headline] == []
    assert yahoo.played_weeks == []


def test_a_week_with_no_opponent_is_just_its_place_in_the_season() -> None:
    week = nba_provider(FakeYahoo(matchup_dates=None)).week_of("", 2)

    assert (week.opponent, week.categories, week.window) == (None, [], "Week 2")


@pytest.mark.parametrize("week", [0, 6])
def test_a_week_outside_the_season_is_not_found(week: int) -> None:
    provider = nba_provider(FakeYahoo())

    with pytest.raises(NotFoundError):
        provider.week_of("", week)
    with pytest.raises(NotFoundError):
        provider.games_of("", week)


def test_between_seasons_there_is_no_week_to_open() -> None:
    provider = nba_provider(FakeYahoo(), league=replace(yahoo_league(), current_week=None))

    assert provider.summary("").weeks is None
    with pytest.raises(NotFoundError):
        provider.week_of("", 1)


def test_a_weeks_real_games_are_those_inside_its_dates_marked_where_you_have_players() -> None:
    slate = [
        ScheduledGame(week=0, date="2026-02-08", home="LAL", away="BOS"),  # the day before the week
        ScheduledGame(week=0, date="2026-02-10", home="LAL", away="GSW", status="complete"),
        ScheduledGame(week=0, date="2026-02-11", home="NYK", away="MIA"),
    ]
    games = nba_provider(FakeYahoo(), nba=FakeNBA(slate=slate)).games_of("", 5).games

    assert [(g.away, g.home) for g in games] == [("GSW", "LAL"), ("MIA", "NYK")]
    assert "final" in games[0].detail
    assert [p.name for p in games[0].yours] == ["Roster One"]  # an LAL forward
    assert [p.name for p in games[0].theirs] == ["Their Team One"]  # your opponent's, at the same club
    assert games[1].yours == games[1].theirs == []


def test_a_weeks_days_count_who_each_lineup_can_start_and_none_without_daily_slots() -> None:
    """Two PF slots: you have an LAL forward and one on the injured list, they an LAL forward ruled out with no return."""
    slate = [ScheduledGame(week=0, date="2026-02-10", home="LAL", away="GSW")]
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine"), make_player("Hurt", key="hurt", selected_position="IL")])
    yahoo.others["t.2"] = [make_player("Theirs", key="theirs", status="O")]
    yahoo.slots = {"PF": 2, "BN": 2, "IL": 1}

    [day] = [d for d in nba_provider(yahoo, nba=FakeNBA(slate=slate)).games_of("", 5).days if d.games]

    assert (day.yours, day.theirs) == (1, 0)
    yahoo.weekly_lineups = True
    assert nba_provider(yahoo, nba=FakeNBA(slate=slate)).games_of("", 5).days == []


def test_a_weeks_days_already_played_count_the_starts_each_side_made_from_the_box_scores() -> None:
    """Tuesday is over. Yahoo had your forward in a PF slot and he played, though he is ruled out now; their starter
    sat out that night. Thursday is still to come and is projected from today's statuses."""
    tuesday, thursday = date(2026, 2, 10), date(2026, 2, 12)
    slate = [
        ScheduledGame(week=0, date=tuesday.isoformat(), home="LAL", away="GSW"),
        ScheduledGame(week=0, date=thursday.isoformat(), home="LAL", away="BOS"),
    ]
    mine = make_player("Now Hurt", key="mine", status="O", selected_position="PF")
    theirs = make_player("Sat Out", key="theirs", selected_position="PF")
    yahoo = FakeYahoo(roster=[mine])
    yahoo.others["t.2"] = [theirs]
    yahoo.slots = {"PF": 2, "BN": 2}
    yahoo.day_lines[tuesday] = {"t.1": [replace(mine, status="")], "t.2": [theirs]}
    scores = box_scores(
        {"m": [replace(game_log("m", 1, 33.0, "LAL"), date=tuesday.isoformat())]},
        {"m": "Now Hurt", "t": "Sat Out"},
    )
    nba = FakeNBA(slate=slate, scores=scores, today=date(2026, 2, 11))

    days = [d for d in nba_provider(yahoo, nba=nba).games_of("", 5).days if d.games]

    assert [(d.day, d.yours, d.theirs) for d in days] == [(tuesday, 1, 0), (thursday, 0, 1)]
    assert yahoo.days_read == [tuesday]


def test_a_weeks_days_played_fall_back_to_the_projection_where_the_lineups_will_not_load() -> None:
    slate = [ScheduledGame(week=0, date="2026-02-10", home="LAL", away="GSW")]
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine", selected_position="PF")])
    yahoo.slots = {"PF": 1}
    yahoo.today_error = YahooAPIError("down")

    [day] = [
        d
        for d in nba_provider(yahoo, nba=FakeNBA(slate=slate, today=date(2026, 2, 11))).games_of("", 5).days
        if d.games
    ]

    assert day.yours == 1


def test_a_daily_weeks_grid_carries_each_sides_players_and_each_opponents_defense() -> None:
    """A guard scored against BOS, so BOS is the only defense ranked: the softest of one, overall and to guards."""
    slate = [ScheduledGame(week=0, date="2026-02-10", home="LAL", away="BOS")]
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine")])
    yahoo.others["t.2"] = [make_player("Theirs", key="theirs")]
    yahoo.slots = {"PF": 2, "BN": 2}
    scores = box_scores({"g1": [game_log("g1", 1, pts=20)]}, {"g1": "A Guard"}, positions={"g1": "PG"})

    grid = nba_provider(yahoo, nba=FakeNBA(slate=slate, scores=scores)).schedule_grid("", 5)

    assert (grid.period, grid.positions, grid.groups) == ("day", ["PG", "SG", "SF", "PF", "C"], [])
    assert [(r.club, r.yours, r.theirs) for r in grid.rows] == [("BOS", 0, 0), ("LAL", 1, 1)]
    [game] = [g for day in grid.rows[1].games for g in day]
    assert (game.opponent, game.home) == ("BOS", True)
    assert [(s.position, s.detail) for s in game.strength][0] == ("", "softest of 1")
    assert [s.position for s in game.strength] == ["", "PG"]
    assert grid.periods[0].key == "2026-02-09" and grid.periods[0].open is not None


def test_a_weekly_lineup_league_draws_no_grid() -> None:
    slate = [ScheduledGame(week=0, date="2026-02-10", home="LAL", away="BOS")]
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine")])
    yahoo.slots = {"PF": 2}
    yahoo.weekly_lineups = True

    assert nba_provider(yahoo, nba=FakeNBA(slate=slate)).schedule_grid("", 5).rows == []


def test_a_daily_weeks_grid_goes_unshaded_where_the_box_scores_would_not_load() -> None:
    slate = [ScheduledGame(week=0, date="2026-02-10", home="LAL", away="GSW")]
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine")])
    yahoo.slots = {"PF": 2, "BN": 2}
    nba = FakeNBA(slate=slate)
    nba.scores_error = SleeperAPIError("down")

    grid = nba_provider(yahoo, nba=nba).schedule_grid("", 5)

    assert [g.strength for r in grid.rows for day in r.games for g in day] == [[], []]


def test_a_grid_opens_on_the_week_being_played_and_refuses_one_outside_the_season() -> None:
    yahoo = FakeYahoo(roster=[make_player("Mine", key="mine")])
    yahoo.slots = {"PF": 1}

    assert nba_provider(yahoo).schedule_grid("").period == "day"
    with pytest.raises(NotFoundError):
        nba_provider(yahoo).schedule_grid("", 999)


def test_a_week_with_no_matchup_has_no_dates_to_list_games_by() -> None:
    assert nba_provider(FakeYahoo(matchup_dates=None)).games_of("", 5).games == []


# ── ESPN's injury report ────────────────────────────────────────────────


def _espn_report(name: str, club: str, back: date | None = date(2026, 11, 22)) -> InjuryReport:
    return InjuryReport(
        name=name,
        club=club,
        status="Out",
        updated=datetime(2026, 11, 17, 23, tzinfo=UTC),
        returns=back,
        injury="Left calf, strain",
        comment=f"{name} (calf) won't play Friday.",
        url="https://espn.example/news",
    )


CURRY = make_player("Stephen Curry", "PG", "GSW", key="curry", status="O", injury_note="Calf")
ESPN_REPORT = FakeESPN(injuries=[_espn_report("Stephen Curry", "GS")])


def test_a_hurt_players_status_cell_says_when_espn_expects_him_back() -> None:
    """Yahoo spells the club GSW and ESPN GS: the join reads both as one club."""
    card = nba_provider(FakeYahoo(roster=[CURRY]), espn=ESPN_REPORT).roster()[0]

    assert card.columns["Status"] == "O"
    assert "~22 Nov" in card.notes["Status"]


def test_a_namesake_on_another_club_borrows_no_return() -> None:
    namesake = make_player("Stephen Curry", team="SAS", key="other", status="O")

    assert nba_provider(FakeYahoo(roster=[namesake]), espn=ESPN_REPORT).roster()[0].notes == {}


def test_a_name_two_players_on_one_club_share_resolves_to_nobody() -> None:
    twins = [CURRY, replace(CURRY, player_key="twin")]

    assert [c.notes for c in nba_provider(FakeYahoo(roster=twins), espn=ESPN_REPORT).roster()] == [{}, {}]


def test_a_player_yahoo_reports_healthy_has_no_status_to_annotate() -> None:
    healthy = replace(CURRY, status="")

    assert nba_provider(FakeYahoo(roster=[healthy]), espn=ESPN_REPORT).roster()[0].notes == {}


def test_the_drawer_shows_espns_injury_its_return_and_the_latest_word() -> None:
    detail = nba_provider(FakeYahoo(roster=[CURRY]), espn=ESPN_REPORT).player("", "curry")

    [injury] = [g for g in detail.groups if g.title == "Injury"]
    stats = {s.label: s.value for s in injury.stats}
    assert (stats["Status"], stats["Back"]) == ("Out", "~22 Nov")
    assert "Stephen Curry (calf) won't play Friday." in stats.values()


def test_a_hurt_players_row_and_drawer_carry_espns_expected_return() -> None:
    provider = nba_provider(FakeYahoo(roster=[CURRY]), espn=ESPN_REPORT)

    expected = provider.roster()[0].expected_return
    assert expected is not None
    assert (expected.day, expected.source, expected.firm, expected.as_of) == (
        date(2026, 11, 22),
        "ESPN",
        True,
        date(2026, 11, 17),
    )
    assert provider.player("", "curry").expected_return == expected


def test_a_player_off_espns_report_carries_no_expected_return() -> None:
    namesake = make_player("Stephen Curry", team="SAS", key="other", status="O")

    assert nba_provider(FakeYahoo(roster=[namesake]), espn=ESPN_REPORT).roster()[0].expected_return is None


def test_off_espns_report_the_drawer_shows_yahoos_status_and_note() -> None:
    detail = nba_provider(FakeYahoo(roster=[CURRY])).player("", "curry")

    [injury] = [g for g in detail.groups if g.title == "Injury"]
    assert [(s.label, s.value) for s in injury.stats] == [("Status", "Out"), ("Body part", "Calf")]


def test_a_healthy_player_has_no_injury_group() -> None:
    detail = nba_provider(FakeYahoo(roster=[make_player("A B", key="ab")]), espn=ESPN_REPORT).player("", "ab")

    assert "Injury" not in [g.title for g in detail.groups]


def test_an_injury_report_that_will_not_load_leaves_yahoos_status_standing() -> None:
    espn = FakeESPN(injuries_error=ESPNAPIError("down"))

    card = nba_provider(FakeYahoo(roster=[CURRY]), espn=espn).roster()[0]

    assert (card.columns["Status"], card.notes) == ("O", {})


def test_the_model_is_told_when_a_hurt_roster_player_is_back() -> None:
    prompt = nba_provider(FakeYahoo(roster=[CURRY]), espn=ESPN_REPORT).build_context().prompt

    [line] = [line for line in prompt.splitlines() if "Stephen Curry" in line]
    assert "~22 Nov" in line


def test_a_trade_is_priced_knowing_when_a_hurt_player_is_back() -> None:
    yahoo = FakeYahoo(roster=[CURRY], search_results={"Stephen Curry": [CURRY]})
    proposal = TradeProposal(giving=["Stephen Curry"], receiving=[])

    text = nba_provider(yahoo, espn=ESPN_REPORT).build_trade_context("", proposal).prompt

    lines = [line for line in text.splitlines() if line.startswith("- Stephen Curry")]
    assert lines
    assert all("~22 Nov" in line for line in lines)


# ── the add limit ───────────────────────────────────────────────────────


def test_the_add_limit_is_the_leagues_own() -> None:
    labels = {s.label: s.value for s in nba_provider(FakeYahoo(adds_used=1, max_weekly_adds=4)).summary("").headline}

    assert labels["Adds left"] == "3 of 4"


def test_a_league_naming_no_add_limit_falls_back_to_the_configured_one() -> None:
    context = nba_provider(FakeYahoo(adds_used=1, max_weekly_adds=None)).build_context()

    assert context.headline == [Stat(label="Adds left", value="2 of 3", tone="good")]


def test_the_moves_left_are_the_weeks_adds_then_the_waiver_budget_and_order() -> None:
    yahoo = FakeYahoo(adds_used=1, max_weekly_adds=3)
    yahoo.faab, yahoo.priority = "37", 4

    budget = nba_provider(yahoo).move_budget("")

    assert [(b.kind, b.amount, b.limit) for b in budget] == [("adds", 2, 3), ("faab", 37, None), ("priority", 4, None)]


def test_a_league_without_a_waiver_budget_or_order_rations_only_its_adds() -> None:
    assert [b.kind for b in nba_provider(FakeYahoo(adds_used=5, max_weekly_adds=3)).move_budget("")] == ["adds"]


def test_a_waiver_budget_yahoo_prints_unreadably_is_left_out() -> None:
    yahoo = FakeYahoo()
    yahoo.faab = "n/a"

    assert [b.kind for b in nba_provider(yahoo).move_budget("")] == ["adds"]


def test_a_player_on_waivers_clears_the_day_yahoo_says_and_misses_his_games_before_it() -> None:
    claimed = make_player("Brook Lopez", "C", "LAC", key="466.p.3", waiver_date=date(2026, 2, 12))
    free = make_player("Free One", "PG", "LAC", key="466.p.4")
    yahoo = FakeYahoo(available=[claimed, free])
    days = [date(2026, 2, 10), date(2026, 2, 11), date(2026, 2, 12)]
    slate = [ScheduledGame(week=0, date=d.isoformat(), home="LAC", away="BOS") for d in days]
    provider = nba_provider(yahoo, nba=FakeNBA(slate=slate, today=date(2026, 2, 10)))

    [window] = provider.claim_windows("", ["466.p.3", "466.p.4"])

    assert (window.player_id, window.clears, window.missed) == ("466.p.3", date(2026, 2, 12), 2)


def test_a_player_not_on_the_wire_has_no_window() -> None:
    assert nba_provider(FakeYahoo()).claim_windows("", ["nobody"]) == []


# ── a points league ─────────────────────────────────────────────────────

WEIGHTS = {"12": 1.0, "15": 1.2, "16": 1.5, "17": 3.0, "18": 3.0, "19": -1.0}
"""A standard Yahoo points league's weights, by stat id: PTS, REB, AST, STL, BLK, TO."""

POINTS_LEAGUE = yahoo_league(scoring_type="headpoint")


def _points(yahoo: FakeYahoo | None = None, nba: FakeNBA | None = None) -> YahooNBAProvider:
    return nba_provider(yahoo or FakeYahoo(weights=WEIGHTS), nba=nba, league=POINTS_LEAGUE)


def test_a_points_week_is_scored_in_fantasy_points_with_no_category_table() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS)
    yahoo.week_points[5] = (("349.90", "896.45"), ("575.80", "1107.37"))

    summary = _points(yahoo).summary("")

    headline = {s.label: (s.value, s.tone) for s in summary.headline}
    assert headline["Live"] == ("349.90 – 575.80", "warning")
    assert headline["Projected"] == ("896.45 – 1107.37", "warning")
    assert "Categories" not in headline
    assert summary.categories == []
    assert summary.mine is not None and summary.opponent is not None
    assert (summary.mine.points, summary.opponent.points) == ("349.90 pts · 896.45 proj", "575.80 pts · 1107.37 proj")


def test_a_points_week_played_is_won_on_its_final_total() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS)
    yahoo.week_points[3] = (("1185.50", "1192.10"), ("778.80", "917.22"))

    yahoo.played["t.1"] = [make_player("Then Starter", selected_position="C", stats={"12": "87"}, points="140.80")]

    week = _points(yahoo).week_of("", 3)

    assert [(s.label, s.value, s.tone) for s in week.headline] == [("Final", "1185.50 – 778.80", "good")]
    assert week.mine is not None
    assert [(s.player, s.scored, s.scoring) for s in week.mine.lineup] == [("Then Starter", "140.8", "final")]


def test_a_category_league_keeps_its_categories() -> None:
    """A head-to-head categories league is scored as it always was, however Yahoo spells it."""
    league = yahoo_league(scoring_type="headone")

    summary = nba_provider(FakeYahoo(weights=WEIGHTS), league=league).summary("")

    assert {s.label for s in summary.headline} >= {"Categories"}
    assert len(summary.categories) == len(CATEGORIES)


def test_a_points_league_with_no_weights_is_read_as_a_category_one() -> None:
    """There is nothing to sum a player's line with, so no fantasy-point column claims one."""
    card = nba_provider(FakeYahoo(), league=POINTS_LEAGUE).roster()[0]

    assert "FPTS" not in card.columns


def test_a_points_leagues_season_reads_each_weeks_fantasy_points() -> None:
    """The league's scoring type, read once from the league list, settles how the schedule scores a week too."""
    yahoo = FakeYahoo(weights=WEIGHTS)
    yahoo.week_points[3] = (("1185.50", ""), ("778.80", ""))

    season = _points(yahoo).schedule("").season

    assert next(row.result for row in season if row.label == "Week 3") == "1185.50-778.80"


def test_a_points_leagues_rows_carry_yahoos_fantasy_points_a_game() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS, roster=[make_player("A B", key="ab")])
    yahoo.lines = {Average.LAST_MONTH: {"ab": YahooLine(stats={"12": "20.1"}, points="32.67")}}

    card = _points(yahoo).roster()[0]

    assert (card.columns["FPTS"], card.values["FPTS"]) == ("32.67", pytest.approx(32.67))


def test_a_points_row_with_no_form_shows_a_dash() -> None:
    card = (
        _points(FakeYahoo(weights=WEIGHTS, available=[make_player("Free Man")]))
        .free_agents("", PlayerQuery())
        .players[0]
    )

    assert card.columns["FPTS"] == "—"
    assert "FPTS" not in card.values


def test_a_rivals_roster_in_a_points_league_carries_the_same_column() -> None:
    card = _points().roster_of("", "t.2")[0]

    assert "FPTS" in card.columns


def test_a_points_leagues_drawer_is_headed_by_yahoos_fantasy_points_a_game_this_season() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS, roster=[make_player("A B", key="ab")])
    yahoo.lines = {
        Average.SEASON: {"ab": YahooLine(stats={"12": "20.1"}, points="32.67")},
        Average.LAST_MONTH: {"ab": YahooLine(stats={"12": "24.0"}, points="38.10")},
    }

    detail = _points(yahoo).player("", "ab")

    assert (detail.headline, detail.headline_label) == ("32.67", "fpts/game, season")
    groups = {g.title: {s.label: s.value for s in g.stats} for g in detail.groups}
    assert (groups["Season"]["FPTS"], groups["Last 30 days"]["FPTS"]) == ("32.67", "38.10")


def test_a_points_drawer_without_a_season_says_so() -> None:
    detail = _points(FakeYahoo(weights=WEIGHTS, roster=[make_player("A B", key="ab")])).player("", "ab")

    assert (detail.headline, detail.headline_label) == ("", "No games this season")


def test_a_points_leagues_scout_ranks_the_wire_by_fantasy_points_a_game() -> None:
    wire = [make_player("Scorer", key="s"), make_player("Stopper", key="b"), make_player("Unknown", key="u")]
    form = FakeNBA(stats={"Scorer": _form(pts=30), "Stopper": _form(pts=10, blk=5)})
    yahoo = FakeYahoo(weights=WEIGHTS, available=wire, stat_leaders={"BLK": [make_player("Leader", key="l")]})

    context = _points(yahoo, form).build_context()

    assert list(context.candidate_lines) == ["Scorer", "Stopper"]  # 30 a game, then 25; no line, no rank
    assert "PTS 1, REB 1.2" in context.prompt
    assert "Top in" not in context.prompt  # categories lead nothing in a points league


def test_a_points_leagues_trade_is_priced_in_fantasy_points() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS, search_results={"A B": [make_player("A B")]})
    form = FakeNBA(stats={"A B": _form(played=12, pts=20)})

    context = _points(yahoo, form).build_trade_context("", TradeProposal(giving=["A B"], receiving=[]))

    assert "= 20.0 fpts" in context.prompt
    assert "fantasy points" in context.situation


# ── the week's decisions ────────────────────────────────────────────────


def _line(pts: float, reb: float = 5.0, ast: float = 3.0, blk: float = 0.5, minutes: float = 28.0) -> PlayerStats:
    """Ten identical games of this line, with steady-enough minutes to leave his worth un-nudged."""
    games = [
        NBAGameLog(
            player_id="p",
            date=f"2026-01-{i + 1:02d}",
            opponent="BOS",
            stats={"pts": pts, "reb": reb, "ast": ast, "blk": blk},
        )
        for i in range(10)
    ]
    return PlayerStats(recent=RecentForm(games=10, line=nine_cat(games)), minutes=(minutes,) * 10)


STARTER = make_player("Starter", "PF", "LAL", key="starter", selected_position="PF")
BENCHED = make_player("Benched", "PF", "BOS", key="benched", selected_position="BN")
SPARE = make_player("Spare", "C", "MIA", key="spare", selected_position="BN")
STREAMER = make_player("Streamer", "SF", "NYK", key="streamer")
WEEK_FORM = {"Starter": _line(30), "Benched": _line(24), "Spare": _line(8), "Streamer": _line(12)}
WEEK_GAMES = {"LAL": 1, "BOS": 3, "MIA": 1, "NYK": 4}
WEEK_DAY = date(2026, 2, 11)
WEEK_SLATE = [ScheduledGame(week=0, date=WEEK_DAY.isoformat(), home="BOS", away="NYK", status="pre_game")]
"""Today, inside FakeYahoo's week: the bench player's club plays, the starter's rests."""
START = f"start:{WEEK_DAY.isoformat()}:benched:starter"


STARTER_MONTH = YahooLine(stats={"12": "28.4", "15": "6.1", "16": "2.9"}, points="44.70")
"""Yahoo's average over the starter's last month: what his row shows, apart from the form his week is weighed on."""


def _averaged(yahoo: FakeYahoo) -> FakeYahoo:
    yahoo.lines = {Average.LAST_MONTH: {"starter": STARTER_MONTH}}
    return yahoo


def _decisions(
    league: YahooLeague = POINTS_LEAGUE, untouchable: FakeUntouchable | None = None, **extra: Any
) -> YahooNBAProvider:
    yahoo = _averaged(FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS, **extra))
    return nba_provider(
        yahoo,
        nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY),
        league=league,
        untouchable=untouchable,
    )


def test_a_points_leagues_rows_read_games_left_and_fantasy_points_a_game() -> None:
    summary = _decisions().summary("")

    assert summary.mine is not None
    [row] = summary.mine.lineup
    assert row.value == "1G · 44.70 fpts/g"


def test_a_bench_player_playing_today_starts_over_a_starter_who_rests_and_a_free_agent_streams_in() -> None:
    actions = _decisions().summary("").actions

    assert actions is not None
    assert [a.key for a in actions] == [START, "stream:streamer:spare"]
    start, stream = actions
    assert [(p.name, p.held) for p in start.players] == [("Benched", "bench"), ("Starter", "starter")]
    assert stream.drop == "spare"


def test_a_start_today_locks_at_the_tip_off_of_the_player_it_starts_and_a_stream_is_left_undated() -> None:
    """The starter rests, so only the bench player's game has a tip-off; Yahoo publishes no time a claim lands."""
    tip_off = datetime(2026, 2, 12, 0, 30, tzinfo=UTC)
    espn = FakeESPN(scoreboard=[ScoreboardGame(home="BOS", away="NYK", state="pre", kickoff=tip_off)])
    yahoo = _averaged(FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS))
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)

    actions = nba_provider(yahoo, nba=nba, espn=espn, league=POINTS_LEAGUE).summary("").actions or []

    dated = {a.key: (a.deadline.at, a.deadline.locks) if a.deadline else None for a in actions}
    assert dated == {START: (tip_off, "tip-off"), "stream:streamer:spare": None}


def test_an_untouchable_player_is_never_the_drop_for_a_stream() -> None:
    untouchable = FakeUntouchable("spare")

    actions = _decisions(untouchable=untouchable).summary("").actions or []

    assert all(a.drop != "spare" for a in actions)
    assert untouchable.asked == [POINTS_LEAGUE.league_key]


def _claimable(cleared: date | None, priority: int = 0) -> list[Action]:
    """The week's to-do list with Streamer's club playing 11-14 Feb, and Streamer on waivers until `cleared`;
    you at `priority` in the waiver order."""
    streamer = replace(STREAMER, waiver_date=cleared)
    yahoo = _averaged(FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[streamer], weights=WEIGHTS))
    yahoo.priority = priority
    nyk = [date(2026, 2, day) for day in (11, 12, 13, 14)]
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY, dated={"NYK": nyk})
    return nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("").actions or []


def test_nobody_you_already_have_a_claim_waiting_on_is_suggested_again() -> None:
    yahoo = _averaged(FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS))
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    provider = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE)
    assert any(a.player_id == "streamer" for a in provider.summary("").actions or [])

    yahoo.waiting = [_waiting_claim("streamer", "Streamer")]

    assert not any(a.player_id == "streamer" for a in provider.summary("").actions or [])


def test_a_player_on_waivers_streams_in_as_a_claim_weighed_on_the_games_from_the_day_he_clears() -> None:
    [stream] = [a for a in _claimable(date(2026, 2, 12)) if a.kind == "waiver"]
    [free] = [a for a in _claimable(None) if a.kind == "waiver"]

    assert stream.player_id == free.player_id == "streamer"
    assert [p.held for p in stream.players] == ["waivers", "bench"]
    assert "Claim Streamer" in stream.title
    assert "3 games" in stream.title  # the 12th to the 14th
    games = [[f.value for f in a.players[0].figures if f.label == "G left"] for a in (stream, free)]
    assert games == [["3"], ["4"]]


def test_a_claim_says_where_you_stand_in_the_waiver_order() -> None:
    [stream] = [a for a in _claimable(date(2026, 2, 12), priority=7) if a.kind == "waiver"]

    assert "#7" in stream.reason and "Thu 12 Feb" in stream.reason


def test_a_claim_whose_games_after_clearing_add_less_than_the_streaming_floor_is_not_suggested() -> None:
    """Two games of Streamer for one of Spare is a game and a bit of Spare's: short of `STREAM_GAMES`."""
    assert [a for a in _claimable(date(2026, 2, 13)) if a.kind == "waiver"] == []


def test_the_week_reads_streams_from_the_top_of_the_wire_leaving_the_deep_list_to_the_free_agents_page() -> None:
    """The summary is the page opened most: five pages of Yahoo's wire, not sixteen, each one the Free agents page
    reads too, so either serves the other."""
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)

    nba_provider(yahoo, nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES), league=POINTS_LEAGUE).summary("")

    assert yahoo.wire_depths is not None
    assert all(depth <= WIRE_DEPTH[sort] for sort, depth in yahoo.wire_depths.items())
    assert sum(-(-depth // PAGE) for depth in yahoo.wire_depths.values()) == 5


def test_with_no_adds_left_nothing_streams() -> None:
    actions = _decisions(adds_used=3).summary("").actions

    assert actions is not None
    assert [a.key.split(":")[0] for a in actions] == ["start"]


def _categories(forecast: FakeForecast) -> YahooNBAProvider:
    """`_decisions` in a category league, its week played out by `forecast`."""
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER])
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    return nba_provider(yahoo, nba=nba, league=yahoo_league(), forecast=forecast)


def test_a_category_leagues_pickups_are_weighed_on_the_matchup_its_forecast_plays() -> None:
    """One simulation for the page and the list: the summary hands over the very matchup the week's chance reads."""
    forecast = FakeForecast(dict.fromkeys((c.label for c in CATEGORIES), 0.5))
    provider = _categories(forecast)

    provider.summary("")

    assert forecast.played[0] == provider.matchup_input("")


def test_a_category_leagues_start_lists_the_close_categories_taking_it_back_would_cost() -> None:
    """Benched starts over Starter, who has no game today: undone, Benched's game is off the week. Points falls
    from even to 40% without him, rebounds by a point, which is the forecast's noise."""
    chances = dict.fromkeys((c.label for c in CATEGORIES), 0.5)
    forecast = FakeForecast(chances, moved=chances | {"PTS": 0.4, "REB": 0.49})

    [start] = [a for a in _categories(forecast).summary("").actions or [] if a.kind == "lineup"]

    assert (start.player_id, start.replaces, start.swings) == ("benched", "starter", ["PTS"])
    [priced] = [m.categories.moves for m in forecast.played if m.categories and m.categories.moves]
    assert [(m.key, [(line.player_id, line.games) for line in m.lines]) for m in priced] == [
        (start.key, [("benched", -1)])
    ]


def test_a_category_leagues_start_lists_the_close_categories_it_gives_up() -> None:
    """Undone, Benched's game is off the week: points falls to 40%, and rebounds rise to 60%, which the start
    therefore costs."""
    chances = dict.fromkeys((c.label for c in CATEGORIES), 0.5)
    forecast = FakeForecast(chances, moved=chances | {"PTS": 0.4, "REB": 0.6})

    [start] = [a for a in _categories(forecast).summary("").actions or [] if a.kind == "lineup"]

    assert (start.swings, start.costs) == (["PTS"], ["REB"])


def test_a_points_leagues_start_is_not_priced_category_by_category() -> None:
    forecast = FakeForecast(win=0.5)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)

    actions = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, forecast=forecast).summary("").actions or []

    assert [a.swings for a in actions if a.kind == "lineup"] == [[]]
    assert len(forecast.played) == 1


def test_a_category_leagues_stream_names_the_close_categories_it_targets() -> None:
    """Every category but points all but settled: what the streamer adds to points is what he targets."""
    chances = dict.fromkeys((c.label for c in CATEGORIES), 0.99) | {"PTS": 0.5}

    [stream] = [a for a in _categories(FakeForecast(chances)).summary("").actions or [] if a.kind == "waiver"]

    assert stream.player_id == "streamer"
    assert "PTS" in stream.reason and "REB" not in stream.reason


def test_a_category_leagues_stream_lists_the_close_categories_making_it_adds_in_the_weeks_simulation() -> None:
    """Priced as starts are: Streamer's starts in, Spare's out. Points rises from even to 60%; rebounds by a point,
    the forecast's noise, from all but won. The start beside it is priced as its undo: taking it back drops points to 40%."""
    chances = dict.fromkeys((c.label for c in CATEGORIES), 0.99) | {"PTS": 0.5}
    forecast = FakeForecast(chances, moved=chances | {"PTS": 0.4})
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER])
    # Ten minutes a night: a stream, never a keeper.
    stats = {**WEEK_FORM, "Streamer": PlayerStats({**_line(12), "minutes": (10.0,) * 10})}
    nba = FakeNBA(stats=stats, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    provider = nba_provider(yahoo, nba=nba, league=yahoo_league(), forecast=forecast)
    first = provider.summary("").actions or []
    [key] = [a.key for a in first if a.pickup == "streamer"]
    forecast.by_move = {key: chances | {"PTS": 0.6, "REB": 1.0}}

    actions = provider.summary("").actions or []

    [stream] = [a for a in actions if a.pickup == "streamer"]
    [start] = [a for a in actions if a.kind == "lineup"]
    assert (stream.player_id, stream.swings) == ("streamer", ["PTS"])
    assert start.swings == ["PTS"]
    [priced] = [m.categories.moves for m in forecast.played if m.categories and m.categories.moves][-1:]
    lines = next(m.lines for m in priced if m.key == key)
    assert [(line.player_id, line.games > 0) for line in lines] == [("streamer", True), ("spare", False)]


def test_a_week_that_cannot_be_simulated_weighs_its_pickups_on_every_category_alike() -> None:
    failing = FakeForecast(error=UnsupportedError("One", "a forecast"))

    with_chances = _categories(FakeForecast()).summary("").actions
    without = _categories(failing).summary("").actions

    assert failing.played
    assert [a.key for a in without or []] == [a.key for a in with_chances or []]


def test_a_points_league_plays_the_week_out_for_its_pickups_but_weighs_no_category() -> None:
    """The week all but lost puts its add on the season; a points league has no categories to weigh."""
    forecast = FakeForecast(categories={"PTS": 0.99}, win=0.02)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(24)}, games=WEEK_GAMES)

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, forecast=forecast).summary("")

    assert len(forecast.played) == 1
    assert [a.pickup for a in summary.actions or [] if a.kind == "waiver"] == ["keeper"]


def test_a_keeper_stands_where_his_teammates_splits_will_not_load() -> None:
    forecast = FakeForecast(categories={"PTS": 0.99}, win=0.02)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(24)}, games=WEEK_GAMES)
    provider = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, forecast=forecast)
    nba.scores_error = SleeperAPIError("box scores down")

    summary = provider.summary("")

    assert [a.pickup for a in summary.actions or [] if a.kind == "waiver"] == ["keeper"]


def test_a_hurt_player_counts_only_the_games_from_his_return() -> None:
    week = (date(2026, 11, 16), date(2026, 11, 22))
    dated = {"GSW": [date(2026, 11, 18), date(2026, 11, 21), date(2026, 11, 22)]}
    hurt = replace(CURRY, slot="PG")

    def row(espn: FakeESPN) -> str:
        yahoo = FakeYahoo(roster=[hurt], weights=WEIGHTS, matchup_dates=week)
        summary = nba_provider(
            yahoo, nba=FakeNBA(stats={"Stephen Curry": _line(30)}, dated=dated), league=POINTS_LEAGUE, espn=espn
        ).summary("")
        assert summary.mine is not None
        return summary.mine.lineup[0].value

    assert row(ESPN_REPORT).startswith("1G")  # back the 22nd, the week's last game
    assert row(FakeESPN()).startswith("0G")  # out, and nobody says when he is back


def test_a_hurt_player_out_several_straight_with_no_firm_return_counts_no_games() -> None:
    """ESPN still dates his return the 21st, but its own word is 'day-to-day' four games into his absence."""
    week = (date(2026, 11, 16), date(2026, 11, 22))
    dated = {"GSW": [date(2026, 11, 18), date(2026, 11, 21), date(2026, 11, 22)]}
    hurt = replace(CURRY, slot="PG")

    def row(missed: int) -> str:
        scores = box_scores(
            {
                "curry": [game_log("curry", 8, 34.0, "GSW", pts=30)],
                "mate": [game_log("mate", 8 + d, 30.0, "GSW", pts=10) for d in range(missed + 1)],
            },
            {"curry": "Stephen Curry", "mate": "Draymond Green"},
        )
        report = replace(
            _espn_report("Stephen Curry", "GS", back=date(2026, 11, 21)),
            comment="Curry (calf) is considered day-to-day as he progresses in his rehab.",
        )
        nba = FakeNBA(stats={"Stephen Curry": _line(30)}, dated=dated, scores=scores)
        yahoo = FakeYahoo(roster=[hurt], weights=WEIGHTS, matchup_dates=week)
        summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, espn=FakeESPN(injuries=[report])).summary("")
        assert summary.mine is not None
        return summary.mine.lineup[0].value

    assert row(MISSED).startswith("0G")
    assert row(MISSED - 1).startswith("2G")  # the 21st and 22nd, from the return the report gives


def test_a_keeper_whose_own_storys_text_puts_him_in_trade_talk_says_so() -> None:
    """His club's feed is silent; the story on his ESPN page says it in its third sentence."""
    story = NewsArticle(
        article_id="41",
        published=datetime.now(UTC) - timedelta(days=1),
        headline="Knicks notebook",
        api_url="https://content.example/v1/sports/news/41",
    )
    espn = FakeESPN()
    espn.rosters = [Athlete(athlete_id="9", name="Streamer", club="NY")]
    espn.athlete_news = {"9": [story]}
    espn.stories = {"41": "The Knicks won. Brunson scored 30. Streamer is a trade candidate, sources say."}
    forecast = FakeForecast(categories={"PTS": 0.99}, win=0.02)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(24)}, games=WEEK_GAMES)

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, forecast=forecast, espn=espn).summary("")

    [item] = [a for a in summary.actions or [] if a.kind == "waiver"]
    assert item.pickup == "keeper" and "Knicks notebook" in item.reason
    assert espn.athletes_asked == ["9"]


def test_a_rostered_player_his_own_story_puts_in_trade_talk_is_a_note_and_his_injury_is_kept() -> None:
    story = NewsArticle(
        article_id="51",
        published=datetime.now(UTC) - timedelta(days=1),
        headline="Starter keeps rolling",
        api_url="https://content.example/v1/sports/news/51",
    )
    espn = FakeESPN(injuries=[_espn_report("Spare", "MIA")])
    espn.rosters = [Athlete(athlete_id="5", name="Starter", club="LAL")]
    espn.athlete_news = {"5": [story]}
    espn.stories = {"51": "Starter scored 30. The Lakers could trade him before the deadline."}
    days = FakeDayLog()
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES)

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, espn=espn, days=days).summary("")

    [note] = [a for a in summary.actions or [] if a.key == "talk:starter"]
    assert note.kind == "trade" and "Starter keeps rolling" in note.reason
    assert [h.injury for h in days.injuries()["spare"]] == ["Left calf, strain"]


def test_a_keeper_his_own_news_puts_in_trade_talk_says_so() -> None:
    story = NewsArticle(
        article_id="1",
        published=datetime.now(UTC) - timedelta(days=1),
        headline="Knicks' Streamer emerges as a trade candidate",
    )
    forecast = FakeForecast(categories={"PTS": 0.99}, win=0.02)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(24)}, games=WEEK_GAMES)
    espn = FakeESPN(news={"NY": [story]})

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE, forecast=forecast, espn=espn).summary("")

    [item] = [a for a in summary.actions or [] if a.kind == "waiver"]
    assert item.pickup == "keeper" and story.headline in item.reason


@pytest.mark.parametrize("league", [yahoo_league(), POINTS_LEAGUE], ids=["categories", "points"])
def test_the_wire_leads_with_who_can_play_this_week_not_the_best_a_game_ruled_out(league: YahooLeague) -> None:
    """Out until after the week, Curry's game is the wire's best and adds nothing to it."""
    week = (date(2026, 11, 16), date(2026, 11, 22))
    available = make_player("Available", "SF", "NYK", key="available")
    days = [date(2026, 11, 18), date(2026, 11, 20), date(2026, 11, 22)]
    form = FakeNBA(stats={"Stephen Curry": _line(30), "Available": _line(12)}, dated={"GSW": days, "NYK": days})
    espn = FakeESPN(injuries=[_espn_report("Stephen Curry", "GS", back=date(2026, 11, 27))])
    weights = WEIGHTS if league is POINTS_LEAGUE else None
    yahoo = FakeYahoo(roster=[STARTER], available=[CURRY, available], weights=weights, matchup_dates=week)

    agents = nba_provider(yahoo, nba=form, league=league, espn=espn).free_agents("", PlayerQuery()).players

    assert [card.player_id for card in agents] == ["available", "curry"]
    assert (agents[1].columns["Status"], agents[1].notes["Status"]) == ("O", "back ~27 Nov")
    assert [card.values.get(GAMES_COLUMN) for card in agents] == [3.0, 0.0]
    assert agents[0].roles[GAMES_COLUMN] == "games"


def test_a_week_to_come_reads_each_players_games_in_it() -> None:
    week = _decisions(league=replace(POINTS_LEAGUE, end_week=21)).week_of("", 6)

    assert week.mine is not None
    assert week.mine.lineup[0].value.startswith("1G")
    assert week.actions is None


def test_the_model_reads_each_players_week_and_judges_the_same_list_the_page_shows() -> None:
    provider = _decisions()

    context, summary = provider.build_context(), provider.summary("")

    assert [t.key for t in context.tasks] == [a.key for a in summary.actions or []]
    [benched] = [line for line in context.prompt.splitlines() if line.startswith("- Benched")]
    assert "WEEK: 3G" in benched
    assert "T1" in context.prompt and "Streamer" in context.prompt
    assert context.listed == frozenset({"Benched", "Starter", "Streamer", "Spare"})
    assert context.worth["Benched"] > context.worth["Spare"]


def test_a_wire_that_will_not_load_leaves_the_weeks_rows_and_starts_standing() -> None:
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    yahoo.wire_error = YahooCaptureMissingError("players")
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    provider = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE)

    summary = provider.summary("")

    assert [a.key for a in summary.actions or []] == [START]
    assert summary.mine is not None and summary.mine.lineup[0].value.startswith("1G")


# ── the week, simulated ─────────────────────────────────────────────


def _simulated(yahoo: FakeYahoo, league: Any = None) -> YahooNBAProvider:
    """My Roster One and Their Team One both play for the Lakers, twice inside the week, off two recent games each."""
    slate = [
        ScheduledGame(week=1, date=day, home="LAL", away="DEN", status="pre_game")
        for day in ("2026-02-12", "2026-02-14")
    ]
    played = [
        NBAGameLog(player_id="p", date="2026-02-01", opponent="BOS", stats={"pts": 20.0, "reb": 5.0}),
        NBAGameLog(player_id="p", date="2026-01-30", opponent="NYK", stats={"pts": 10.0, "reb": 10.0}),
    ]
    nba = FakeNBA(slate=slate, logs={"Roster One": played, "Their Team One": played})
    return nba_provider(yahoo, nba=nba, league=league)


def test_a_category_week_is_simulated_from_its_board_and_both_rosters_games_left() -> None:
    yahoo = FakeYahoo()
    yahoo.week_stats[5] = ({"12": "100"}, {"12": "90"})

    matchup = _simulated(yahoo).matchup_input("466.l.1")

    assert matchup is not None and matchup.categories is not None
    week = matchup.categories
    assert dict(zip(week.stats, week.board_mine, strict=True))["pts"] == 100.0
    assert [(line.player_id, line.games) for line in (*week.mine, *week.theirs)] == [
        ("roster-one", 2),
        ("their-team-one", 2),
    ]
    assert matchup == _simulated(yahoo).matchup_input("466.l.1")  # the same seed every read


def test_a_points_week_is_simulated_in_fantasy_points_on_top_of_yahoos_live_total() -> None:
    yahoo = FakeYahoo(weights={"12": 1.0, "15": 1.0})
    yahoo.week_points[5] = (("349.90", "896.45"), ("575.80", "1107.37"))

    matchup = _simulated(yahoo, POINTS_LEAGUE).matchup_input("466.l.1")

    assert matchup is not None and matchup.categories is None
    assert [(o.floor, o.games, o.samples) for o in matchup.mine] == [(349.9, 0, ()), (0.0, 2, (25.0, 20.0))]
    assert matchup.theirs[0].floor == 575.8


def _valued(league: Any = None, slots: dict[str, int] | None = None) -> YahooNBAProvider:
    """`_simulated`, with every player's form read, so the Value column has a scale, and Waiver One on the wire."""
    slate = [
        ScheduledGame(week=1, date=day, home="LAL", away="DEN", status="pre_game")
        for day in ("2026-02-12", "2026-02-14")
    ]
    played = [
        NBAGameLog(player_id="p", date="2026-02-01", opponent="BOS", stats={"pts": 20.0, "reb": 5.0}),
        NBAGameLog(player_id="p", date="2026-01-30", opponent="NYK", stats={"pts": 10.0, "reb": 10.0}),
    ]
    names = ("Roster One", "Their Team One", "Waiver One")
    form = {"Roster One": _line(24), "Their Team One": _line(12, reb=9), "Waiver One": _line(8, reb=2)}
    nba = FakeNBA(slate=slate, logs=dict.fromkeys(names, played), stats=form)
    yahoo = FakeYahoo(weights={"12": 1.0, "15": 1.2}) if league is POINTS_LEAGUE else FakeYahoo()
    yahoo.slots = slots or {}
    return nba_provider(yahoo, nba=nba, league=league)


def test_a_category_weeks_games_are_valued_on_the_value_columns_scale_and_the_wire_ranged() -> None:
    provider = _valued()

    week = provider.matchup_input("466.l.1")
    wired = provider.matchup_input("466.l.1", candidates=["waiver-one"])

    assert week is not None and week.categories is not None
    assert all(len(line.values) == 2 for line in (*week.categories.mine, *week.categories.theirs))
    assert wired is not None
    [ranged] = wired.ranged
    assert (ranged.player_id, ranged.games, len(ranged.samples)) == ("waiver-one", 2, 2)
    ranges = ForecastEngine(provider).wire("466.l.1", ["waiver-one"])[1]
    assert (ranges["waiver-one"].unit, ranges["waiver-one"].games) == ("value", 2)


def test_a_points_leagues_free_agent_is_ranged_in_fantasy_points() -> None:
    provider = _valued(POINTS_LEAGUE)

    chances, ranges = ForecastEngine(provider).wire("466.l.1", ["waiver-one"])

    # Two games of 20+5×1.2=26 and 10+10×1.2=22 points: two nights, so 44 to 52 before the form spread.
    found = ranges["waiver-one"]
    assert chances == [] and (found.unit, found.games) == ("", 2)
    assert 40 < found.floor <= found.median <= found.ceiling < 58


def test_a_free_agent_is_ranged_only_over_the_nights_the_lineup_would_start_him() -> None:
    full, open_ = _valued(slots={"Util": 1}), _valued(slots={"Util": 2})

    assert ForecastEngine(full).wire("466.l.1", ["waiver-one"])[1] == {}
    assert ForecastEngine(open_).wire("466.l.1", ["waiver-one"])[1]["waiver-one"].games == 2


def test_a_week_without_an_opponent_is_not_simulated() -> None:
    assert _simulated(FakeYahoo(matchup_dates=None)).matchup_input("466.l.1") is None
    between = replace(yahoo_league(), current_week=None)
    assert _simulated(FakeYahoo(), between).matchup_input("466.l.1") is None


def test_a_league_scoring_each_players_best_game_or_no_points_is_not_simulated() -> None:
    best = FakeYahoo(weights={"12": 1.0})
    best.best_game = True

    with pytest.raises(UnsupportedError):
        _simulated(best, POINTS_LEAGUE).matchup_input("466.l.1")
    with pytest.raises(UnsupportedError):
        _simulated(FakeYahoo(), POINTS_LEAGUE).matchup_input("466.l.1")


def test_a_weekly_lineup_counts_only_todays_starters() -> None:
    yahoo = FakeYahoo(roster=[make_player("Roster One", selected_position="BN")])
    yahoo.weekly_lineups = True

    matchup = _simulated(yahoo).matchup_input("466.l.1")

    assert matchup is not None and matchup.categories is not None
    assert matchup.categories.mine == ()


def test_every_week_finished_but_the_first_can_be_rebuilt_where_the_week_can_be_forecast() -> None:
    best = FakeYahoo()
    best.best_game = True
    between = replace(yahoo_league(), current_week=None)

    provider = _simulated(FakeYahoo())

    assert isinstance(provider, ForecastProvider)
    assert provider.played_weeks("466.l.1") == [2, 3, 4]
    assert _simulated(best).played_weeks("466.l.1") == []
    assert _simulated(FakeYahoo(), between).played_weeks("466.l.1") == []
    assert _simulated(FakeYahoo(), POINTS_LEAGUE).played_weeks("466.l.1") == []


WEEK_START, WEEK_END = date(2026, 2, 9), date(2026, 2, 15)


def _side(key: str, name: str, points: str = "", **stats: str) -> MatchupSide:
    return MatchupSide(team_key=key, name=name, points=points, stats=dict(stats))


def _played(first: MatchupSide, second: MatchupSide, status: str = "postevent", consolation: bool = False) -> Pairing:
    return Pairing(start=WEEK_START, end=WEEK_END, mine=first, opponent=second, status=status, consolation=consolation)


def _rebuilt(yahoo: FakeYahoo, days: FakeDayLog | None = None, league: Any = None) -> YahooNBAProvider:
    """Week 3 played: you (t.1, listed second) against t.2, and t.3 against t.4; each side one Laker, who played
    twice before the week and once in it, and twice more inside the week."""
    slate = [
        ScheduledGame(week=1, date=day, home="LAL", away="DEN", status="complete")
        for day in ("2026-02-12", "2026-02-14")
    ]
    logs = [
        NBAGameLog(player_id="p", date="2026-02-10", opponent="DEN", stats={"pts": 99.0, "reb": 0.0}),
        NBAGameLog(player_id="p", date="2026-02-01", opponent="BOS", stats={"pts": 20.0, "reb": 5.0}),
        NBAGameLog(player_id="p", date="2026-01-30", opponent="NYK", stats={"pts": 10.0, "reb": 10.0}),
    ]
    names = {"t.1": "Mine", "t.2": "Theirs", "t.3": "Third", "t.4": "Fourth"}
    yahoo.day_lines[WEEK_START] = {
        key: [make_player(f"{name} One", key=f"{key}.p", selected_position="PF", status="O")]
        for key, name in names.items()
    }
    nba = FakeNBA(slate=slate, logs={f"{name} One": logs for name in names.values()})
    return nba_provider(yahoo, nba=nba, league=league, days=days)


def test_a_category_week_played_is_rebuilt_as_it_stood_before_it_began_yours_from_your_side() -> None:
    yahoo = FakeYahoo()
    pts, reb = (c.yahoo_stat for c in CATEGORIES if c.label in ("PTS", "REB"))
    yahoo.league_matchups = {
        3: [
            _played(
                _side("t.2", "Theirs", **{pts: "300", reb: "150"}), _side("t.1", "Mine", **{pts: "350", reb: "100"})
            ),
            _played(_side("t.3", "Third"), _side("t.4", "Fourth")),
            _played(_side("t.5", "Fifth"), _side("t.6", "Sixth"), consolation=True),
            _played(_side("t.7", "Seventh"), _side("t.8", "Eighth"), status="midevent"),
        ]
    }

    played = _rebuilt(yahoo).played_matchups("466.l.1", 3)

    assert len(played) == 2
    [yours] = [p for p in played if p.yours]
    assert yahoo.days_read == [WEEK_START]
    assert (yours.mine, yours.theirs) == (1.0, 1.0)
    assert {name: result for name, result in yours.categories.items() if name in ("PTS", "REB")} == {
        "PTS": 1.0,
        "REB": 0.0,
    }
    week = yours.matchup.categories
    assert week is not None
    assert not any(week.board_mine) and not any(week.board_theirs)
    [mine] = week.mine
    # Today's "O" is not that week's: nobody was kept as ruled out, so he starts both games.
    assert (mine.player_id, mine.games) == ("t.1.p", 2)
    # Drawn from the games before the week alone, not the one inside it.
    assert sorted(dict(zip(week.stats, game, strict=True))["pts"] for game in mine.samples) == [10.0, 20.0]


def test_who_was_ruled_out_is_read_from_the_record_of_the_weeks_first_day() -> None:
    yahoo = FakeYahoo()
    yahoo.league_matchups = {3: [_played(_side("t.1", "Mine"), _side("t.2", "Theirs"))]}
    days = FakeDayLog(statuses={WEEK_START: {"t.1.p": "O"}})

    [played] = _rebuilt(yahoo, days).played_matchups("466.l.1", 3)

    assert played.matchup.categories is not None and played.matchup.categories.mine == ()


def test_a_points_week_played_is_rebuilt_on_nothing_and_ended_on_its_points() -> None:
    yahoo = FakeYahoo(weights=WEIGHTS)
    yahoo.league_matchups = {3: [_played(_side("t.1", "Mine", "612.5"), _side("t.2", "Theirs", "580.0"))]}

    [played] = _rebuilt(yahoo, league=POINTS_LEAGUE).played_matchups("466.l.1", 3)

    assert (played.mine, played.theirs, played.yours, played.categories) == (612.5, 580.0, True, {})
    boards = [o for o in played.matchup.mine if o.player_id.startswith("board:")]
    assert [o.floor for o in boards] == [0.0]


def test_a_week_with_no_settled_matchup_rebuilds_nothing() -> None:
    yahoo = FakeYahoo()
    yahoo.league_matchups = {3: []}

    assert _rebuilt(yahoo).played_matchups("466.l.1", 3) == []


# ── a schedule not yet final ────────────────────────────────────────────

UNSCHEDULED = [date(2026, 2, 10), date(2026, 2, 11), date(2026, 2, 12)]
"""Days inside the default matchup week, 9-15 Feb, the schedule has no games for yet."""


def _pending(league: YahooLeague = POINTS_LEAGUE, unscheduled: list[date] = UNSCHEDULED) -> YahooNBAProvider:
    yahoo = _averaged(FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS))
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, unscheduled=unscheduled)
    return nba_provider(yahoo, nba=nba, league=league)


def test_a_week_with_days_unscheduled_says_so_in_its_header_rows_and_to_do_list() -> None:
    summary = _pending().summary("")

    assert ("Schedule", "not final") in [(s.label, s.value) for s in summary.headline]
    assert summary.mine is not None and summary.mine.lineup[0].value.startswith("1+G · ")
    assert summary.actions and all(a.reason.endswith(PROVISIONAL) for a in summary.actions)


def test_a_week_fully_scheduled_reads_its_games_left_as_a_count() -> None:
    summary = _pending(unscheduled=[]).summary("")

    assert "Schedule" not in [s.label for s in summary.headline]
    assert summary.mine is not None and summary.mine.lineup[0].value.startswith("1G · ")


def test_a_browsed_week_being_played_with_days_unscheduled_says_so_and_a_week_played_does_not() -> None:
    provider = _pending()

    assert "Schedule" in [s.label for s in provider.week_of("", 5).headline]
    assert "Schedule" not in [s.label for s in provider.week_of("", 4).headline]


def test_the_fixtures_of_a_week_with_days_unscheduled_carry_a_note_naming_them() -> None:
    assert "10-12 Feb" in _pending().games_of("", 5).note
    assert _pending(unscheduled=[]).games_of("", 5).note == ""


def test_a_week_with_days_unscheduled_is_simulated_as_provisional() -> None:
    matchup = _pending(league=yahoo_league()).matchup_input("466.l.1")

    plain = _simulated(FakeYahoo()).matchup_input("466.l.1")
    assert matchup is not None and matchup.provisional
    assert plain is not None and not plain.provisional


def test_the_scouts_schedule_names_the_days_still_to_be_scheduled() -> None:
    assert "10-12 Feb" in _pending().build_context().extra


# ── the weeks ahead ─────────────────────────────────────────────────────

AHEAD_DAYS = {"LAL": [7, 9, 11, 13], "BOS": [8], "MIA": [8, 10], "NYK": [7, 9, 11, 13]}
"""Week 6, 7-13 December: Starter's and Streamer's clubs play four, Benched's one, Spare's two."""


def _ahead(
    yahoo: FakeYahoo | None = None, league: YahooLeague | None = None, unscheduled: list[date] | None = None
) -> YahooNBAProvider:
    """Week 5 being played, week 6 dated on the scoreboard, and no matchup in the weeks after."""
    yahoo = yahoo or FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    side = MatchupSide(team_key="t.1", name="My Team", points="", stats={})
    yahoo.season_weeks = {6: Pairing(start=date(2026, 12, 7), end=date(2026, 12, 13), mine=side, opponent=side)}
    slate = [
        ScheduledGame(week=0, date=f"2026-12-{day:02d}", home=club, away="ZZZ")
        for club, days in AHEAD_DAYS.items()
        for day in days
    ]
    return nba_provider(
        yahoo,
        nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=slate, unscheduled=unscheduled),
        league=league or replace(POINTS_LEAGUE, end_week=20),
    )


def test_basketball_plans_its_weeks_ahead_in_games_and_streams_into_a_heavy_one() -> None:
    provider = _ahead()
    assert isinstance(provider, OutlookProvider)

    outlook = provider.weeks_ahead("466.l.1")

    assert outlook.measure == "games"
    [week] = outlook.weeks  # the weeks without a matchup are left out
    assert (week.week, week.points, week.heavy) == (6, 6, True)  # one slot: a game a day on six days
    assert "Streamer" in week.fix
    assert "drop Spare" in week.fix
    assert week.gain == 2


def test_a_player_on_waivers_weeks_ahead_counts_only_the_nights_after_he_clears() -> None:
    def week(cleared: date) -> WeekAhead:
        streamer = replace(STREAMER, waiver_date=cleared)
        yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[streamer], weights=WEIGHTS)
        [found] = _ahead(yahoo).weeks_ahead("466.l.1").weeks
        return found

    claimed = week(date(2026, 12, 8))  # the 9th, 11th and 13th: one more than Spare
    assert "Claim Streamer" in claimed.fix
    assert "clears 8 Dec" in claimed.fix
    assert claimed.gain == 1
    assert week(date(2026, 12, 10)).fix == ""  # the 11th and 13th: no more than Spare


def test_another_managers_weeks_ahead_read_his_roster_and_an_unknown_team_is_refused() -> None:
    provider = _ahead()

    [week] = provider.weeks_ahead("466.l.1", "t.2").weeks
    assert week.points == 4  # Their Team One, at LAL: four games

    with pytest.raises(TeamNotFoundError):
        provider.weeks_ahead("466.l.1", "t.9")


def test_no_weeks_ahead_between_seasons_or_after_the_last() -> None:
    between = replace(POINTS_LEAGUE, current_week=None, end_week=20)

    assert _ahead(league=between).weeks_ahead("466.l.1").weeks == []
    assert _ahead(league=POINTS_LEAGUE).weeks_ahead("466.l.1").weeks == []  # week 5 is the last


def test_a_wire_that_will_not_load_leaves_the_weeks_ahead_without_a_stream() -> None:
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    yahoo.wire_error = YahooCaptureMissingError("the wire")

    [week] = _ahead(yahoo).weeks_ahead("466.l.1").weeks

    assert (week.points, week.fix) == (6, "")


# ── the weeks ahead, planned ────────────────────────────────────────────

PLANNED_DAYS = {**AHEAD_DAYS, "NYK": [10, 12]}
"""Week 6 again, Streamer's club now playing the 10th, Spare's lone night alone, and the 12th, which nobody's has."""


def _planned(
    untouchable: FakeUntouchable | None = None,
    league: YahooLeague | None = None,
    slots: dict[str, int] | None = None,
    hurt: Sequence[YahooPlayer] = (),
) -> YahooNBAProvider:
    """One lineup slot, as the weeks ahead read it: Starter's four nights, Benched's 8th, Spare's 8th and 10th."""
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE, *hurt], available=[STREAMER], weights=WEIGHTS)
    yahoo.slots = slots or {}
    side = MatchupSide(team_key="t.1", name="My Team", points="", stats={})
    yahoo.season_weeks = {6: Pairing(start=date(2026, 12, 7), end=date(2026, 12, 13), mine=side, opponent=side)}
    slate = [
        ScheduledGame(week=0, date=f"2026-12-{day:02d}", home=club, away="ZZZ")
        for club, days in PLANNED_DAYS.items()
        for day in days
    ]
    return nba_provider(
        yahoo,
        nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=slate),
        league=league or replace(POINTS_LEAGUE, end_week=20),
        untouchable=untouchable,
    )


def test_basketball_plans_its_weekly_adds_over_the_outlooks_weeks_in_what_the_games_started_are_worth() -> None:
    provider = _planned()
    assert isinstance(provider, MovePlanProvider)

    inputs = provider.plan_inputs("466.l.1")

    [week] = inputs.periods
    assert (week.period, week.label) == (6, "Week 6")
    # One slot a night: Starter's four at 42, Benched's 8th at 36, Spare's 10th at 20.
    assert week.base == 4 * 42 + 36 + 20
    [move] = inputs.candidates
    assert (move.add_id, move.drop_id) == ("streamer", "spare")
    assert move.gains == [24 - 20 + 24]  # the 10th started by a better player, and the 12th nobody had
    assert (inputs.allowance.kind, inputs.allowance.amount, inputs.allowance.hit) == ("adds", 3, 0)
    assert (inputs.renewal.per_period, inputs.renewal.rolls) == (3, False)
    assert "adds" in [b.kind for b in inputs.budget]
    assert inputs.lineups is not None and inputs.boosts == [] and inputs.funds is None
    assert inputs.unit == "pts"  # a points league counts the games started in its points


def test_the_plan_makes_the_add_in_the_week_it_gains() -> None:
    plan = plan_moves(_planned().plan_inputs("466.l.1"))

    assert [[m.title for m in s.moves] for s in plan.best.steps] == [["Streamer for Spare"]]
    assert plan.best.gain == 28
    assert not plan.best.steps[0].rolled  # adds left unused are gone, never kept for later


def test_the_leagues_slots_seat_each_night_best_first_and_a_pickup_they_cannot_seat_gains_nothing() -> None:
    """A PF and a C slot: the 8th seats Benched and Spare both; Streamer, a forward of the wrong kind, sits."""
    inputs = _planned(slots={"PF": 1, "C": 1, "BN": 2}).plan_inputs("466.l.1")

    assert inputs.periods[0].base == 4 * 42 + 36 + 2 * 20
    assert inputs.candidates == []


def test_a_player_in_an_injured_slot_starts_no_night_planned() -> None:
    hurt = make_player("Hurt", "SF", "NYK", key="hurt", selected_position="IL")

    assert _planned(hurt=[hurt]).plan_inputs("466.l.1").periods[0].base == 4 * 42 + 36 + 20


def test_an_untouchable_is_never_the_add_planned_to_make_way() -> None:
    assert _planned(FakeUntouchable("spare")).plan_inputs("466.l.1").candidates == []


def test_no_weeks_are_planned_between_seasons() -> None:
    between = replace(POINTS_LEAGUE, current_week=None, end_week=20)

    inputs = _planned(league=between).plan_inputs("466.l.1")

    assert (inputs.periods, inputs.candidates, inputs.allowance.amount) == ([], [], 3)


# ── the wire, judged ────────────────────────────────────────────────────

ROOKIE = make_player("Rookie", "PG", "BOS", key="rookie")


def _wire() -> YahooNBAProvider:
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER, ROOKIE], weights=WEIGHTS)
    return nba_provider(yahoo, nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES), league=POINTS_LEAGUE)


def test_a_free_agents_line_carries_his_id_his_week_and_the_drop_he_streams_over() -> None:
    provider = _wire()
    assert isinstance(provider, WireProvider)

    context = provider.build_wire_context("466.l.1", ["streamer"])

    line = context.targets["streamer"]
    assert line.startswith("- [id streamer] Streamer")
    assert "WEEK: 4G" in line
    assert "streams over Spare" in line
    assert line in context.prompt
    assert "Starter" in context.prompt  # the roster that could make way
    assert context.candidate_lines["Streamer"] == line


def test_a_free_agent_streams_over_nobody_untouchable_and_the_model_is_told_who_is() -> None:
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER, ROOKIE], weights=WEIGHTS)
    provider = nba_provider(
        yahoo,
        nba=FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES),
        league=POINTS_LEAGUE,
        untouchable=FakeUntouchable("spare"),
    )

    context = provider.build_wire_context("466.l.1", ["streamer"])

    assert "Spare" not in context.targets["streamer"]
    assert "Spare" in context.constraints


def test_a_free_agents_line_is_the_same_whoever_is_asked_about_beside_him() -> None:
    provider = _wire()

    alone = provider.build_wire_context("466.l.1", ["streamer"]).targets["streamer"]
    together = provider.build_wire_context("466.l.1", ["rookie", "streamer"]).targets["streamer"]

    assert alone == together


def test_a_rostered_or_unknown_player_is_not_judged_as_a_free_agent() -> None:
    with pytest.raises(PlayerNotFoundError) as caught:
        _wire().build_wire_context("466.l.1", ["streamer", "spare", "nobody"])

    assert caught.value.names == ["spare", "nobody"]


def test_a_free_agent_is_judged_without_a_week_when_there_is_no_matchup() -> None:
    yahoo = FakeYahoo(roster=[STARTER], available=[STREAMER], weights=WEIGHTS, matchup_dates=None)
    provider = nba_provider(yahoo, nba=FakeNBA(stats=WEEK_FORM), league=POINTS_LEAGUE)

    line = provider.build_wire_context("466.l.1", ["streamer"]).targets["streamer"]

    assert "WEEK" not in line
    assert "fits" not in line


def test_a_week_ahead_the_nba_has_yet_to_schedule_is_provisional() -> None:
    [week] = _ahead(unscheduled=[date(2026, 12, 10)]).weeks_ahead("466.l.1").weeks

    assert (week.provisional, week.fix) == (True, "")
    assert _ahead().weeks_ahead("466.l.1").weeks[0].provisional is False


# ── who is trending on the wire ─────────────────────────────────────────


def _role(window: float, latest: float, minutes: float, before: float) -> PlayerStats:
    """Fifteen games averaging `window` points, the last five `latest` on `minutes` a game against `before`."""
    return PlayerStats(
        recent=RecentForm(games=15, line={"PTS": window}),
        last_5={"PTS": latest},
        minutes=(minutes,) * 5,
        role=Role(games=5, minutes=minutes, window=before),
    )


RISER = replace(make_player("Riser", "SF", "SAC", key="riser"), rostered=34.0, rostered_change=12.0)
STEADIER = replace(make_player("Steadier", "SF", "NYK", key="steadier"), rostered=60.0, rostered_change=-2.0)
FALLER = replace(make_player("Faller", "SG", "LAC", key="faller"), rostered=20.0, rostered_change=0.0)
TRENDS = {
    "Riser": _role(window=12.0, latest=22.0, minutes=37.7, before=33.5),
    "Steadier": _role(window=14.0, latest=14.0, minutes=30.0, before=30.0),
    "Faller": _role(window=16.0, latest=6.0, minutes=20.6, before=25.9),
}


@pytest.mark.parametrize("league", [yahoo_league(), POINTS_LEAGUE], ids=["categories", "points"])
def test_the_wire_ranks_a_riser_over_a_steadier_player_and_drops_a_faller(league: YahooLeague) -> None:
    """Every club plays three: the order is a game's value, which leans on the last five where minutes moved."""
    weights = WEIGHTS if league is POINTS_LEAGUE else None
    yahoo = FakeYahoo(roster=[STARTER], available=[FALLER, STEADIER, RISER], weights=weights)
    nba = FakeNBA(stats={**TRENDS, "Starter": _line(20)}, games={"SAC": 3, "NYK": 3, "LAC": 3, "LAL": 3})

    agents = nba_provider(yahoo, nba=nba, league=league).free_agents("", PlayerQuery()).players

    assert [card.player_id for card in agents] == ["riser", "steadier", "faller"]


def test_the_wire_shows_which_way_his_minutes_and_his_rostered_share_moved_in_text() -> None:
    yahoo = FakeYahoo(roster=[STARTER], available=[RISER, STEADIER, FALLER])
    nba = FakeNBA(stats={**TRENDS, "Starter": _line(20)}, games={"SAC": 3, "NYK": 3, "LAC": 3, "LAL": 3})

    agents = nba_provider(yahoo, nba=nba).free_agents("", PlayerQuery()).players
    rows = {card.player_id: card for card in agents}

    assert rows["riser"].columns["Min"] == "37.7 ↑ (33.5)"
    assert rows["faller"].columns["Min"] == "20.6 ↓ (25.9)"
    assert rows["steadier"].columns["Min"] == "30.0"
    assert rows["riser"].values["Min"] == pytest.approx(37.7)
    assert (rows["riser"].columns["Rost"], rows["riser"].values["Rost"]) == ("34% ↑12", 34.0)
    assert rows["steadier"].columns["Rost"] == "60% ↓2"
    assert rows["faller"].columns["Rost"] == "20%"
    assert "33.5" in rows["riser"].notes["Min"] and "12" in rows["riser"].notes["Rost"]


def test_a_roster_carries_no_trend_columns_and_a_wire_without_shares_no_rostered_one() -> None:
    yahoo = FakeYahoo(roster=[STARTER], available=[make_player("Plain", key="plain")])

    provider = nba_provider(yahoo, nba=FakeNBA(stats={"Plain": _line(12)}))

    assert "Rost" not in provider.free_agents("", PlayerQuery()).players[0].columns
    assert "Min" not in provider.roster()[0].columns


def test_a_backup_whose_role_a_returning_starter_propped_up_is_flagged_on_the_wire() -> None:
    """Duren played two games before getting hurt: too few for a split, and Reed's role is the one he left."""
    today = datetime.now(PACIFIC).date()
    logs = {
        "d1": [game_log("d1", d, 20.0, team="DET") for d in (1, 2)],
        "r1": [game_log("r1", d, 26.0, team="DET", pts=12) for d in range(1, 11)],
    }
    scores = box_scores(logs, {"d1": "Jalen Duren", "r1": "Paul Reed"}, team="DET", positions={"d1": "C", "r1": "C"})
    nba = FakeNBA(stats={"Paul Reed": _line(12)}, scores=scores)
    nba.seasons[("Jalen Duren", "2025")] = NBASeason(player_id="d1", season="2025", games=70, minutes=2100.0, totals={})
    espn = FakeESPN(injuries=[_espn_report("Jalen Duren", "DET", back=today + timedelta(days=2))])
    reed = make_player("Paul Reed", "PF,C", "DET", key="reed")

    [row] = nba_provider(FakeYahoo(available=[reed]), nba=nba, espn=espn).free_agents("", PlayerQuery()).players

    assert row.dependence is not None
    assert (row.dependence.direction, row.dependence.teammates[0].name) == ("boosted", "Jalen Duren")


def test_last_seasons_minutes_that_will_not_load_leave_the_returning_starter_unflagged() -> None:
    today = datetime.now(PACIFIC).date()
    logs = {
        "d1": [game_log("d1", d, 20.0, team="DET") for d in (1, 2)],
        "r1": [game_log("r1", d, 26.0, team="DET", pts=12) for d in range(1, 11)],
    }
    scores = box_scores(logs, {"d1": "Jalen Duren", "r1": "Paul Reed"}, team="DET", positions={"d1": "C", "r1": "C"})
    nba = FakeNBA(stats={"Paul Reed": _line(12)}, scores=scores)
    nba.season_error = SleeperAPIError("down")
    espn = FakeESPN(injuries=[_espn_report("Jalen Duren", "DET", back=today + timedelta(days=2))])
    reed = make_player("Paul Reed", "PF,C", "DET", key="reed")

    [row] = nba_provider(FakeYahoo(available=[reed]), nba=nba, espn=espn).free_agents("", PlayerQuery()).players

    assert row.dependence is None


# ── pickups weighed on the week's open slots ───────────────────────

SLOTTED = {"PF": 1, "C": 1, "Util": 1, "BN": 2, "IL": 1}


def _slotted(*, weekly: bool = False) -> tuple[FakeYahoo, FakeNBA]:
    """The week's to-do list with a lineup of PF, C and Util: today only Boston and New York play."""
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)
    yahoo.slots = SLOTTED
    yahoo.weekly_lineups = weekly
    stats = {**WEEK_FORM, "Streamer": _line(24)}
    return yahoo, FakeNBA(stats=stats, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)


def _games_left(headline: list[Stat]) -> list[str]:
    return [stat.value for stat in headline if stat.label == "Games left"]


def test_the_week_heads_with_the_games_each_side_can_start_and_labels_each_pickup() -> None:
    """Only Benched plays among yours, nobody among theirs; Streamer is three times Spare's points a game. Two of
    five roster spots are open, so he goes into one; with the bench's two gone, Spare makes way."""
    yahoo, nba = _slotted()
    yahoo.league_teams = [replace(t, adds_used=3) if not t.is_mine else t for t in DEFAULT_TEAMS]

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("")
    yahoo.slots = {**SLOTTED, "BN": 0}
    full = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("")

    assert _games_left(summary.headline) == ["1 vs 0"]
    assert [(a.player_id, a.drop, a.pickup) for a in summary.actions or [] if a.kind == "waiver"] == [
        ("streamer", "", "keeper")
    ]
    assert [(a.player_id, a.drop) for a in full.actions or [] if a.kind == "waiver"] == [("streamer", "spare")]


def test_the_forecast_counts_the_starts_the_to_do_list_does() -> None:
    """Benched (PF) and Spare (C) both play today with PF, C and Util open: two starts, though one slot is filled."""
    yahoo, _ = _slotted()
    spare = replace(SPARE, team="BOS")
    yahoo.roster_players = [STARTER, BENCHED, spare]
    yahoo.league_teams = [replace(t, adds_used=3) if not t.is_mine else t for t in DEFAULT_TEAMS]
    played = [game_log("p", 1, pts=10.0)]
    logs = {p.name: played for p in [STARTER, BENCHED, spare, *yahoo.roster("t.2")]}
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY, logs=logs)
    provider = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE)

    matchup = provider.matchup_input("")

    assert matchup is not None
    mine = sum(o.games for o in matchup.mine)
    summary = provider.summary("")
    theirs = sum(o.games for o in matchup.theirs)
    assert _games_left(summary.headline) == [f"{mine} vs {theirs}"]
    assert mine == 2
    assert (summary.mine and summary.mine.starts_left, summary.opponent and summary.opponent.starts_left) == (
        mine,
        theirs,
    )


def test_the_race_in_games_counts_what_the_opponents_adds_left_could_stream_in() -> None:
    """Their Team has adds left and an open slot tonight, when Streamer (New York) plays: one start it could add."""
    yahoo, nba = _slotted()

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("")

    assert _games_left(summary.headline) == [nba_week.volume(1, 0, 1)[0].value]
    yahoo.teams_error = YahooAPIError("down")
    assert _games_left(nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("").headline) == ["1 vs 0"]


@pytest.mark.parametrize("broken", ["weekly", "schedule"])
def test_without_nights_to_place_them_pickups_are_weighed_on_games_left_and_no_race_is_shown(broken: str) -> None:
    yahoo, nba = _slotted(weekly=broken == "weekly")
    if broken == "schedule":
        nba.left_error = SleeperAPIError("down")

    summary = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("")

    assert _games_left(summary.headline) == []
    assert [a.player_id for a in summary.actions or [] if a.kind == "waiver"] == ["streamer"]


def _reed_week(scores_error: Exception | None = None) -> list[Action]:
    """Paul Reed on the wire, Duren due back in two days with two games beside him: the #238 case."""
    today = datetime.now(PACIFIC).date()
    logs = {
        "d1": [game_log("d1", d, 20.0, team="DET") for d in (1, 2)],
        "r1": [game_log("r1", d, 26.0, team="DET", pts=12) for d in range(1, 11)],
    }
    scores = box_scores(logs, {"d1": "Jalen Duren", "r1": "Paul Reed"}, team="DET", positions={"d1": "C", "r1": "C"})
    nba = FakeNBA(stats={**WEEK_FORM, "Paul Reed": _line(24)}, games={**WEEK_GAMES, "DET": 3}, scores=scores)
    nba.seasons[("Jalen Duren", "2025")] = NBASeason(player_id="d1", season="2025", games=70, minutes=2100.0, totals={})
    nba.scores_error = scores_error
    espn = FakeESPN(injuries=[_espn_report("Jalen Duren", "DET", back=today + timedelta(days=2))])
    reed = make_player("Paul Reed", "PF,C", "DET", key="reed")
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[reed], weights=WEIGHTS)
    provider = nba_provider(yahoo, nba=nba, espn=espn, league=POINTS_LEAGUE)
    return [a for a in provider.summary("").actions or [] if a.kind == "waiver"]


def test_a_pickup_whose_role_a_returning_starter_propped_up_is_a_streamer_never_a_keeper() -> None:
    """Three times Spare's points a game: a keeper, but for Duren coming back."""
    [item] = _reed_week()

    assert (item.player_id, item.pickup) == ("reed", "streamer")


def test_box_scores_that_will_not_load_weigh_pickups_without_teammates() -> None:
    [item] = _reed_week(scores_error=SleeperAPIError("down"))

    assert (item.player_id, item.pickup) == ("reed", "keeper")


def _thybulle_week(back: timedelta | None) -> list[Action]:
    """The Thybulle case: five games beside Reaves and five without, enough for a split rather than a `Returning`
    flag, and fourteen points without him against six beside him; Reaves out
    until `back` from today, or simply missing from the box scores, with no return dated, where None."""
    today = datetime.now(PACIFIC).date()
    logs = {
        "a1": [game_log("a1", d, 34.0, team="DET", pts=20) for d in range(1, 6)],
        "t1": [game_log("t1", d, 26.0, team="DET", pts=6 if d <= 5 else 14) for d in range(1, 11)],
    }
    scores = box_scores(
        logs, {"a1": "Austin Reaves", "t1": "Matisse Thybulle"}, team="DET", positions={"a1": "SG", "t1": "SF"}
    )
    nba = FakeNBA(stats={**WEEK_FORM, "Matisse Thybulle": _line(24)}, games={**WEEK_GAMES, "DET": 3}, scores=scores)
    espn = FakeESPN(injuries=[] if back is None else [_espn_report("Austin Reaves", "DET", back=today + back)])
    thybulle = make_player("Matisse Thybulle", "SG,SF", "DET", key="thybulle")
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[thybulle], weights=WEIGHTS)
    actions = nba_provider(yahoo, nba=nba, espn=espn, league=POINTS_LEAGUE).summary("").actions or []
    return [a for a in actions if a.kind == "waiver"]


@pytest.mark.parametrize("back", [None, timedelta(days=30)], ids=["no return dated", "back past three weeks"])
def test_a_pickup_whose_role_is_his_own_and_whose_value_holds_is_a_keeper(back: timedelta | None) -> None:
    [item] = _thybulle_week(back)

    assert (item.player_id, item.pickup) == ("thybulle", "keeper")


@pytest.mark.parametrize("days", [3, 20])
def test_a_pickup_whose_role_is_a_starters_back_within_three_weeks_lets_nobody_better_go(days: int) -> None:
    """Six points a game beside Reaves, back within three weeks: never a keeper, and not worth losing Spare's twenty
    for the rest of the season to stream."""
    assert _thybulle_week(timedelta(days=days)) == []


@pytest.mark.parametrize(("line", "pickup"), [(10, "streamer"), (24, "keeper")])
def test_a_pickup_whose_value_a_game_falls_short_of_his_drops_target_is_a_streamer(line: int, pickup: str) -> None:
    """Spare is worth 20 fpts a game, so a keeper must beat 24 (`MARGIN`): Streamer's 22 falls short and only his
    four games to Spare's one bring him in, for the week; at 36 he holds for the season."""
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(line)}, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)

    actions = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).summary("").actions or []

    assert [(a.player_id, a.drop, a.pickup) for a in actions if a.kind == "waiver"] == [("streamer", "spare", pickup)]


@pytest.mark.parametrize(("line", "pickup"), [(10, "streamer"), (24, "keeper")])
def test_each_free_agent_reads_streamer_or_keeper_by_the_bar_a_to_do_keeper_clears(line: int, pickup: str) -> None:
    """Spare, the weakest you could drop, is worth 20 fpts a game: a keeper must beat 24."""
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(line)}, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)

    page = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).free_agents("", PlayerQuery())

    assert page.watchable
    assert [(c.player_id, c.pickup) for c in page.players] == [("streamer", pickup)]


def test_a_free_agent_the_to_do_list_would_not_keep_reads_streamer_on_his_row_whatever_his_value() -> None:
    """Thirty-six fpts a game, but on bench minutes: the to-do list's keeper test (`actions.keeps`) turns him down."""
    benched = _line(24, minutes=HOT_MINUTES - 4)
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": benched}, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS)

    page = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).free_agents("", PlayerQuery())

    assert [(c.player_id, c.pickup) for c in page.players] == [("streamer", "streamer")]


def test_a_roster_that_will_not_load_leaves_the_wire_unmarked() -> None:
    nba = FakeNBA(stats={**WEEK_FORM, "Streamer": _line(24)}, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    yahoo = FakeYahoo(
        roster=[STARTER, BENCHED, SPARE], available=[STREAMER], weights=WEIGHTS, roster_error=YahooAPIError("down")
    )

    page = nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).free_agents("", PlayerQuery())

    assert [(c.player_id, c.pickup) for c in page.players] == [("streamer", None)]


COACH_FIRED = NewsArticle(
    article_id="coach", published=datetime.now(UTC), headline="Lakers fire coach JJ Redick", summary="Interim named."
)


def test_the_scout_states_a_clubs_story_once_and_each_of_its_players_points_at_it() -> None:
    yahoo = FakeYahoo(
        roster=[make_player("Roster One", team="LAL", key="r1"), make_player("Roster Two", team="LAL", key="r2")],
        stat_leaders={"BLK": [make_player("Free Agent One", team="BOS", key="fa-1")]},
    )

    context = nba_provider(yahoo, espn=FakeESPN(news={"LAL": [COACH_FIRED]})).build_context()

    outside_tasks = context.prompt.replace(task_lines(context.tasks), "")
    assert outside_tasks.count(COACH_FIRED.headline) == 1 and COACH_FIRED.headline in context.situation
    assert all("team news" in context.roster_lines[name] for name in ("Roster One", "Roster Two"))
    assert "team news" not in context.candidate_lines["Free Agent One"]


def test_a_wire_call_on_one_player_carries_his_clubs_story() -> None:
    candidate = make_player("Free Agent One", team="LAL", key="fa-1")
    yahoo = FakeYahoo(roster=[make_player("Roster One", team="BOS")], available=[candidate])

    context = nba_provider(yahoo, espn=FakeESPN(news={"LAL": [COACH_FIRED]})).build_wire_context("", ["fa-1"])

    assert COACH_FIRED.headline in context.prompt and "team news" in context.targets["fa-1"]


def test_club_news_that_will_not_load_leaves_the_scout_as_it_was() -> None:
    yahoo = FakeYahoo(roster=[make_player("Roster One", team="LAL")])

    context = nba_provider(yahoo, espn=FakeESPN(error=ESPNAPIError("down"))).build_context()

    assert "team news" not in context.roster_lines["Roster One"]


# ── a day of the week ───────────────────────────────────────────────────

WEEK_DAYS = [
    ScheduledGame(week=0, date="2026-02-10", home="LAL", away="BOS", status="complete"),
    ScheduledGame(week=0, date="2026-02-11", home="LAL", away="BOS", status="in_game"),
    ScheduledGame(week=0, date="2026-02-13", home="LAL", away="DEN", status="pre_game"),
]
"""The Lakers on Tuesday (over), Wednesday (on) and Friday (to come), inside the 9-15 February week."""


def _day_yahoo() -> FakeYahoo:
    yahoo = FakeYahoo()
    yahoo.slots = {"PG": 1, "C": 1, "BN": 2}
    yahoo.today_lines = {
        "t.1": [
            make_player("Laker", position="PG", selected_position="PG", stats={"12": "-"}),
            make_player("Idle Big", position="C", team="NYK", selected_position="C", stats={"12": "-"}),
            make_player("Laker Big", position="C", selected_position="BN", stats={"12": "-"}),
        ],
        "t.2": [make_player("Celtic", team="BOS", selected_position="PG", stats={"12": "-"})],
    }
    return yahoo


def test_a_day_of_the_week_being_played_opens_on_today() -> None:
    yahoo = _day_yahoo()
    provider = nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)))

    summary = provider.day_of("", 5)

    assert summary.days is not None
    assert (summary.days.day, summary.days.first, summary.days.last) == (
        date(2026, 2, 11),
        date(2026, 2, 9),
        date(2026, 2, 15),
    )
    assert summary.days.today == date(2026, 2, 11)
    assert yahoo.days_read == [date(2026, 2, 11)]


def test_a_day_of_a_week_not_holding_today_opens_on_its_first() -> None:
    yahoo = _day_yahoo()
    provider = nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 20)))

    summary = provider.day_of("", 4)

    assert summary.days is not None and (summary.days.day, summary.days.today) == (date(2026, 2, 9), None)


def test_a_day_played_reads_each_side_as_slotted_on_it_with_no_projection() -> None:
    yahoo = _day_yahoo()
    tuesday = date(2026, 2, 10)
    yahoo.day_lines[tuesday] = {
        "t.1": [make_player("Laker", position="PG", selected_position="PG", stats={"12": "31", "15": "4"})],
        "t.2": [make_player("Celtic", team="BOS", selected_position="PG", stats={"12": "18", "15": "9"})],
    }
    sleeper = FakeSleeperProjections([_game("Laker", "2026-02-10")])
    provider = nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)), sleeper=sleeper)

    summary = provider.day_of("", 5, tuesday)

    assert summary.mine is not None
    [laker] = summary.mine.lineup
    assert {stat.label: stat.value for stat in laker.line}["PTS"] == "31"
    assert laker.value == ""  # what he did, not what he was projected
    assert {line.name: line.lead for line in summary.categories}["PTS"] == "mine"


def test_a_day_to_come_projects_each_game_and_marks_who_to_start() -> None:
    yahoo = _day_yahoo()
    sleeper = FakeSleeperProjections([_game("Laker", "2026-02-13"), _game("Laker Big", "2026-02-13")])
    provider = nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)), sleeper=sleeper)

    summary = provider.day_of("", 5, date(2026, 2, 13))

    assert summary.mine is not None
    rows = {spot.player: spot for spot in (*summary.mine.lineup, *summary.mine.bench)}
    assert rows["Laker"].value  # projected
    assert rows["Laker Big"].mark == nba_day.START
    assert rows["Idle Big"].tone == "warning"


def test_a_points_league_day_to_come_projects_fantasy_points() -> None:
    yahoo = _day_yahoo()
    yahoo.weights = WEIGHTS
    sleeper = FakeSleeperProjections([_game("Laker", "2026-02-13")])
    provider = nba_provider(
        yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)), sleeper=sleeper, league=POINTS_LEAGUE
    )

    summary = provider.day_of("", 5, date(2026, 2, 13))

    assert summary.mine is not None
    laker = summary.mine.lineup[0]
    assert (laker.scoring, laker.projection) == ("projected", laker.value)
    assert float(laker.projection) > 0


def test_a_day_outside_its_week_is_not_found() -> None:
    provider = nba_provider(_day_yahoo(), nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)))

    with pytest.raises(NotFoundError):
        provider.day_of("", 5, date(2026, 2, 16))


def test_a_day_of_a_week_without_an_opponent_shows_no_sides() -> None:
    yahoo = _day_yahoo()
    yahoo.matchup_dates = None

    summary = nba_provider(yahoo, nba=FakeNBA(today=date(2026, 2, 11))).day_of("", 5)

    assert (summary.mine, summary.days) == (None, None)
    assert yahoo.days_read == []


def test_a_day_whose_schedule_would_not_load_is_shown_without_its_games() -> None:
    yahoo = _day_yahoo()
    nba = FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11))
    nba.between_error = SleeperAPIError("down")

    summary = nba_provider(yahoo, nba=nba).day_of("", 5, date(2026, 2, 13))

    assert summary.mine is not None
    assert not any(spot.today for spot in summary.mine.lineup)


def _sat_out_day(scores: Any, days: FakeDayLog | None = None) -> dict[str, Spot]:
    """Tuesday's rows, both Lakers with a line of noughts, Sleeper's box scores as `scores` hold the day."""
    yahoo = _day_yahoo()
    noughts = {"12": "0", "15": "0", "9004003": "0/0"}
    yahoo.day_lines[date(2026, 2, 10)] = {
        "t.1": [
            make_player("Laker", position="PG", selected_position="PG", stats=noughts),
            make_player("Laker Big", position="C", selected_position="C", stats=noughts),
        ]
    }
    nba = FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11), scores=scores)
    summary = nba_provider(yahoo, nba=nba, days=days).day_of("", 5, date(2026, 2, 10))
    assert summary.mine is not None
    return {spot.player: spot for spot in summary.mine.lineup}


def _log(pid: str, minutes: float, day: str = "2026-02-10") -> NBAGameLog:
    return NBAGameLog(player_id=pid, date=day, opponent="BOS", stats={}, team="LAL", minutes=minutes)


def test_a_line_of_noughts_is_told_apart_by_the_minutes_sleeper_gives_him() -> None:
    """The big played three minutes and filled no column; the guard has no line in Sleeper's box score that day."""
    scores = box_scores({"g": [_log("g", 0.0, "2026-02-08")], "c": [_log("c", 3.0)]}, {"g": "Laker", "c": "Laker Big"})

    rows = _sat_out_day(scores)

    assert rows["Laker"].value == nba_day.DNP
    assert rows["Laker Big"].value != nba_day.DNP and rows["Laker Big"].line


def test_noughts_are_called_nothing_while_sleepers_box_scores_do_not_hold_the_day() -> None:
    scores = box_scores({"g": [_log("g", 30.0, "2026-02-08")]}, {"g": "Laker"})

    assert {row.value for row in _sat_out_day(scores).values()} == {""}


def test_noughts_are_called_nothing_where_sleepers_box_scores_will_not_load() -> None:
    yahoo = _day_yahoo()
    nba = FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11))
    nba.scores_error = SleeperAPIError("down")
    yahoo.day_lines[date(2026, 2, 10)] = {"t.1": [make_player("Laker", selected_position="PG", stats={"12": "0"})]}

    summary = nba_provider(yahoo, nba=nba).day_of("", 5, date(2026, 2, 10))

    assert summary.mine is not None and summary.mine.lineup[0].value == ""


def test_a_days_rows_keep_each_players_games_left_this_week() -> None:
    yahoo = _day_yahoo()
    nba = FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11), games={"LAL": 2, "NYK": 3})

    summary = nba_provider(yahoo, nba=nba).day_of("", 5, date(2026, 2, 13))

    assert summary.mine is not None
    rows = {spot.player: spot for spot in summary.mine.lineup}
    assert "2G" in rows["Laker"].detail
    assert "3G" in rows["Idle Big"].detail


def test_today_records_each_sides_status_and_a_day_played_reads_it_back() -> None:
    yahoo, log = _day_yahoo(), FakeDayLog()
    yahoo.today_lines["t.1"][0] = make_player("Laker", position="PG", selected_position="PG", status="GTD")
    nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 10)), days=log).day_of("", 5)

    assert log.statuses(date(2026, 2, 10))["laker"] == "GTD"
    assert "celtic" in log.statuses(date(2026, 2, 10))

    yahoo.today_lines["t.1"][0] = make_player("Laker", position="PG", selected_position="PG", status="O")
    summary = nba_provider(yahoo, nba=FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 11)), days=log).day_of(
        "", 5, date(2026, 2, 10)
    )

    assert summary.mine is not None and "GTD" in summary.mine.lineup[0].detail.split(" · ")


def test_a_day_that_stood_keeps_who_sat_out_after_sleepers_window_moves_on() -> None:
    log = FakeDayLog()
    scores = box_scores({"g": [_log("g", 0.0, "2026-02-08")], "c": [_log("c", 3.0)]}, {"g": "Laker", "c": "Laker Big"})
    _sat_out_day(scores, log)

    assert log.minutes(date(2026, 2, 10)) == {"laker": 0.0, "laker-big": 3.0}

    rows = _sat_out_day(box_scores({}, {}), log)

    assert rows["Laker"].value == nba_day.DNP
    assert rows["Laker Big"].line


def test_the_week_records_both_sides_statuses_and_every_settled_day_sleeper_holds() -> None:
    """Only the to-do list is opened: today's statuses and the box scores' past days are kept all the same."""
    yahoo, log = FakeYahoo(), FakeDayLog()
    yahoo.roster_players = [make_player("Laker", team="LAL", selected_position="PG", status="GTD")]
    yahoo.others["t.2"] = [make_player("Celtic", team="BOS", selected_position="PG")]
    scores = box_scores(
        {"g": [_log("g", 31.0, "2026-02-08")], "c": [_log("c", 22.0, "2026-02-09")]}, {"g": "Laker", "c": "Celtic"}
    )
    nba = FakeNBA(slate=WEEK_DAYS, today=date(2026, 2, 13), scores=scores, games={"LAL": 3, "BOS": 3})

    nba_provider(yahoo, nba=nba, days=log).summary("")

    assert log.statuses(date(2026, 2, 13)) == {"laker": "GTD", "celtic": ""}
    assert log.pregame(date(2026, 2, 13)) == {"laker": "GTD"}  # his game is still to tip off; the Celtics rest
    assert log.minutes(date(2026, 2, 8)) == {"laker": 31.0, "celtic": 0.0}
    assert log.minutes(date(2026, 2, 9)) == {"laker": 0.0, "celtic": 22.0}


def test_a_roster_read_records_its_players_statuses() -> None:
    yahoo, log = FakeYahoo(), FakeDayLog()
    yahoo.roster_players = [make_player("Laker", status="O", selected_position="PG")]

    nba_provider(yahoo, days=log).roster("")

    assert any(kept == {"laker": "O"} for kept in log.kept_statuses.values())


def test_in_the_playoffs_each_player_carries_his_clubs_games_over_the_weeks_left() -> None:
    """Weeks 19 and 20 share one fake week of dates: LAL plays twice in it, BOS once."""
    slate = [
        ScheduledGame(week=0, date="2026-02-09", home="LAL", away="BOS"),
        ScheduledGame(week=0, date="2026-02-11", home="LAL", away="NYK"),
    ]
    yahoo = FakeYahoo(roster=[make_player("Laker", team="LAL"), make_player("Celtic", team="BOS")])
    league = replace(yahoo_league(), current_week=19, end_week=20)
    provider = nba_provider(yahoo, nba=FakeNBA(slate=slate), league=league)

    runs = {card.player_id: card.values.get(PLAYOFFS_COLUMN) for card in provider.roster("")}
    detail = provider.player("", "laker")

    assert runs["laker"] is not None and runs["celtic"] is not None and runs["laker"] > runs["celtic"]
    assert detail.playoff_run is not None
    assert [(p.label, p.games) for p in detail.playoff_run.periods] == [("W19", 2), ("W20", 2)]
    assert set(provider.playoff_runs("", ["celtic"])) == {"celtic"}


def test_before_the_playoffs_are_in_reach_of_the_season_a_roster_has_no_playoff_column() -> None:
    assert all(PLAYOFFS_COLUMN not in card.columns for card in nba_provider(FakeYahoo()).roster(""))


def test_a_player_comes_in_by_add_or_claim() -> None:
    assert nba_provider(FakeYahoo()).roster_move() == "waiver"


def test_reading_projections_keeps_each_game_yet_to_tip_off_and_none_under_way() -> None:
    """Tomorrow's game and tonight's yet to start are kept; tonight's under way is not."""
    today, tomorrow = date(2026, 12, 5), date(2026, 12, 6)
    rows = [
        GameProjection(player_id=pid, name=pid, team=team, opponent="X", date=day.isoformat(), stats={"pts": 20.0})
        for pid, team, day in (("a", "LAL", tomorrow), ("b", "BOS", today), ("c", "DEN", today))
    ]
    slate = [
        ScheduledGame(week=7, date=today.isoformat(), home="BOS", away="NYK"),
        ScheduledGame(week=7, date=today.isoformat(), home="DEN", away="UTA", status="in_game"),
    ]
    projected = FakeGameProjectionLog()
    provider = nba_provider(
        nba=FakeNBA(today=today, slate=slate), sleeper=FakeSleeperProjections(rows=rows), projected=projected
    )

    provider.feeds.projections(today, tomorrow)

    assert {day: set(kept) for day, kept in projected.days.items()} == {tomorrow: {"a"}, today: {"b"}}


def test_his_drawer_reads_sleepers_record_on_him_against_the_lines_kept_before_his_games() -> None:
    """Thirty and twenty against twenty-five kept before each: five off a game, even overall."""
    days = [date(2026, 11, 30), date(2026, 12, 2)]
    at = datetime(2026, 11, 29, tzinfo=UTC)
    logs = [
        NBAGameLog(player_id="s1", date=day.isoformat(), opponent="BOS", stats={"pts": pts})
        for day, pts in zip(days, (30.0, 20.0), strict=True)
    ]
    projected = FakeGameProjectionLog({day: {"s1": Kept({"pts": 25.0}, at)} for day in days})
    yahoo = FakeYahoo(roster=[make_player("Mine One", key="m1")])

    detail = nba_provider(yahoo, nba=FakeNBA(logs={"Mine One": logs}), projected=projected).player("", "m1")

    [record] = detail.track_record
    assert (record.source, record.games, record.miss, record.lean) == ("Sleeper", 2, 5.0, 0.0)


def test_near_the_playoffs_a_free_agent_whose_club_plays_more_of_them_streams_in_on_an_add_left() -> None:
    """Week 18, the playoffs from 19: Streamer takes this week's add over Filler; Piston, whose Detroit plays three
    games in the playoff weeks to Spare's Miami one, takes another over Spare. Labelled a streamer."""
    filler = make_player("Filler", "C", "MIA", key="filler", selected_position="BN")
    piston = make_player("Piston", "C", "DET", key="piston")
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE, filler], available=[STREAMER, piston], weights=WEIGHTS)
    det = [ScheduledGame(week=0, date=d, home="DET", away="TOR") for d in ("2026-02-09", "2026-02-10", "2026-02-12")]
    slate = [*WEEK_SLATE, *det, ScheduledGame(week=0, date="2026-02-13", home="MIA", away="BOS")]
    stats = {**WEEK_FORM, "Filler": _line(6), "Piston": _line(10)}
    nba = FakeNBA(stats=stats, games={**WEEK_GAMES, "DET": 1}, slate=slate, today=WEEK_DAY)
    league = replace(POINTS_LEAGUE, current_week=18, end_week=20)

    actions = nba_provider(yahoo, nba=nba, league=league).summary("").actions or []
    earlier = nba_provider(yahoo, nba=nba, league=replace(league, current_week=17)).summary("").actions or []

    [late] = [a for a in actions if a.key.startswith("playoff-stream:")]
    assert (late.player_id, late.drop, late.pickup, late.urgency) == ("piston", "spare", "streamer", "later")
    assert not any(a.key.startswith("playoff-stream:") for a in earlier)


def test_a_past_day_is_the_week_as_it_stood_entering_it_and_today_or_later_the_week_itself() -> None:
    """Twelve blocks to seventeen now. Yesterday and today each, your starter blocked 3 and your bench 5 (benched,
    so uncounted), their starter 4: entering yesterday it stood 6 to 9, with every game from then on to play."""
    yahoo = FakeYahoo(roster=[STARTER, BENCHED, SPARE])
    yahoo.today_lines = {
        "t.1": [
            make_player("Starter", selected_position="PF", stats={BLOCKS.yahoo_stat: "3"}),
            make_player("Benched", selected_position="BN", stats={BLOCKS.yahoo_stat: "5"}),
        ],
        "t.2": [make_player("Their Star", position="C", selected_position="C", stats={BLOCKS.yahoo_stat: "4"})],
    }
    nba = FakeNBA(stats=WEEK_FORM, games=WEEK_GAMES, slate=WEEK_SLATE, today=WEEK_DAY)
    provider = nba_provider(yahoo, nba=nba, league=yahoo_league())

    entering = provider.day_matchup("", WEEK_DAY - timedelta(days=1))
    now = provider.matchup_input("")

    assert entering is not None and entering.categories is not None
    assert now is not None and now.categories is not None
    at = entering.categories.stats.index(BLOCKS.made)
    assert (now.categories.board_mine[at], now.categories.board_theirs[at]) == (12.0, 17.0)
    assert (entering.categories.board_mine[at], entering.categories.board_theirs[at]) == (6.0, 9.0)
    assert yahoo.days_read[-2:] == [WEEK_DAY - timedelta(days=1), WEEK_DAY]
    assert provider.day_matchup("", WEEK_DAY) == now
    assert provider.day_matchup("", date(2026, 3, 1)) is None
    assert nba_provider(yahoo, nba=nba, league=POINTS_LEAGUE).day_matchup("", WEEK_DAY - timedelta(days=1)) is None


def _kept_games() -> tuple[FakeNBA, FakeGameProjectionLog]:
    """Two games of Mine One's, thirty and twenty, each with a line of 25 points kept before tip-off."""
    days = [date(2026, 11, 30), date(2026, 12, 2)]
    at = datetime(2026, 11, 29, tzinfo=UTC)
    logs = [
        NBAGameLog(player_id="s1", date=day.isoformat(), opponent="BOS", stats={"pts": scored})
        for day, scored in zip(days, (30.0, 20.0), strict=True)
    ]
    kept = FakeGameProjectionLog({day: {"s1": Kept({"pts": 25.0}, at)} for day in days})
    return FakeNBA(logs={"Mine One": logs}), kept


def test_a_points_leagues_projection_error_is_read_in_its_fantasy_points() -> None:
    nba, projected = _kept_games()
    yahoo = FakeYahoo(roster=[make_player("Mine One", "PG,SG", key="m1")], weights=WEIGHTS)

    source, games = nba_provider(yahoo, nba=nba, projected=projected, league=POINTS_LEAGUE).projected_games("")

    assert source == "Sleeper"
    assert [(g.player_id, g.position, g.projected, g.scored) for g in games] == [
        ("m1", "PG", 25.0, 30.0),
        ("m1", "PG", 25.0, 20.0),
    ]


def test_a_category_leagues_projection_error_is_read_in_category_value_not_points() -> None:
    nba, projected = _kept_games()
    yahoo = FakeYahoo(roster=[make_player("Mine One", key="m1")])

    _, games = nba_provider(yahoo, nba=nba, projected=projected).projected_games("")

    # Valued across the spread of the games themselves: the 30 above the line, the 20 below, by as much.
    assert [g.scored > g.projected for g in games] == [True, False]
    assert games[0].scored - games[0].projected == pytest.approx(games[1].projected - games[1].scored)
    assert games[0].projected != 25.0


def test_a_category_league_plans_in_its_categories_value_not_points() -> None:
    inputs = _planned(league=replace(yahoo_league(), end_week=20)).plan_inputs("466.l.1")

    assert inputs.periods
    assert inputs.unit == "value"
