"""Tests for the Yahoo provider's trades: the context a proposal is judged in, and the market searched for them."""

import logging
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from support.espn import FakeESPN
from support.logs import capture_logs
from support.nba import FakeNBA, FakeYahoo, FakeYahooAuth, make_player, nba_provider, yahoo_team
from support.stores import FakeOfferLog, FakeRankLog, FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.nba.form import PlayerStats, RecentForm, nine_cat
from thefrontoffice.adapters.outbound.competitions.nba.rules import BLOCKS, PACIFIC, POINTS, TURNOVERS
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import ONE_WIN, perceived, reads, trading
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import provider as provider_module
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.provider import YahooNBAProvider
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.trading import DOUBT_DELAY, doubted
from thefrontoffice.adapters.outbound.competitions.perceived import Offered, Reported
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooUnavailableError
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    MovedPlayer,
    YahooLeague,
    YahooSignals,
    YahooTeam,
    YahooTransaction,
)
from thefrontoffice.domain.errors import PlayerNotFoundError, UnsupportedError
from thefrontoffice.domain.models import Build, CompetitionContext, Offer, TradeMarket, TradeProposal, TradeWindow

POINTS_STAT = POINTS.yahoo_stat

# Each module logs through `getLogger(__name__)`, so a module is its logger's
# name — and follows the module if it ever moves. A name is resolved in `reads`.
YAHOO_LOGGER = trading.__name__
READS_LOGGER = reads.__name__


def _giving(yahoo: FakeYahoo, *names: str) -> str:
    """The prompt for giving `names` away for nothing, which names whom each resolved to."""
    return nba_provider(yahoo).build_trade_context("", TradeProposal(giving=list(names), receiving=[])).prompt


def _yahoo_with(*names: str) -> FakeYahoo:
    return FakeYahoo(search_results={n: [make_player(n)] for n in names})


# ── player resolution ───────────────────────────────────────────────────


def test_an_exact_match_resolves() -> None:
    assert "LeBron James" in _giving(_yahoo_with("LeBron James"), "LeBron James")


def test_the_surname_is_tried_when_the_full_name_misses() -> None:
    """'Lebron James' (wrong casing) misses, but 'James' still finds him."""
    yahoo = FakeYahoo(search_results={"James": [make_player("LeBron James")]})
    assert "LeBron James" in _giving(yahoo, "Lebron James")


def test_the_exact_name_wins_among_several_matches() -> None:
    """Yahoo's search matches substrings, so a name can bring others with it."""
    yahoo = FakeYahoo(
        search_results={"James": [make_player("Jalen James"), make_player("LeBron James"), make_player("Mike James")]}
    )
    prompt = _giving(yahoo, "Lebron James")
    assert "LeBron James" in prompt
    assert "Jalen James" not in prompt


def test_an_ambiguous_surname_resolves_to_nobody_rather_than_the_first() -> None:
    """Pricing whichever Williams Yahoo listed first would evaluate a trade
    nobody proposed."""
    yahoo = FakeYahoo(search_results={"Williams": [make_player("Jalen Williams"), make_player("Jaylen Williams")]})
    with capture_logs(READS_LOGGER, logging.WARNING) as logs, pytest.raises(PlayerNotFoundError) as excinfo:
        _giving(yahoo, "Williams")
    assert excinfo.value.names == ["Williams"]
    assert len(logs.at(logging.WARNING)) == 1


# ── trade context ───────────────────────────────────────────────────────


def _context(yahoo: FakeYahoo) -> CompetitionContext:
    proposal = TradeProposal(giving=["LeBron James"], receiving=["Jayson Tatum"])
    return nba_provider(yahoo).build_trade_context("", proposal)


def test_both_sides_and_the_roster_reach_the_prompt() -> None:
    yahoo = _yahoo_with("LeBron James", "Jayson Tatum")
    yahoo.roster_players = [make_player("Existing Starter")]
    prompt = _context(yahoo).prompt
    assert "LeBron James" in prompt
    assert "Jayson Tatum" in prompt
    assert "Existing Starter" in prompt  # the roster-awareness rule needs this


def test_giving_an_untouchable_away_is_named_to_the_model_and_on_the_context() -> None:
    yahoo = FakeYahoo(
        search_results={
            "LeBron James": [make_player("LeBron James", key="lebron")],
            "Jayson Tatum": [make_player("Jayson Tatum", key="tatum")],
        }
    )
    proposal = TradeProposal(giving=["LeBron James"], receiving=["Jayson Tatum"])

    context = nba_provider(yahoo, untouchable=FakeUntouchable("lebron")).build_trade_context("", proposal)
    plain = nba_provider(yahoo).build_trade_context("", proposal)

    assert context.untouchable == frozenset({"LeBron James"})
    assert plain.untouchable == frozenset()
    assert len(context.prompt) > len(plain.prompt)


def test_the_matchup_is_carried_as_the_situation() -> None:
    situation = _context(_yahoo_with("LeBron James", "Jayson Tatum")).situation
    assert "Their Team" in situation
    assert "BLK: 12 vs 17" in situation


def test_the_roster_rides_along_for_the_follow_up_briefing() -> None:
    """A follow-up is seeded from the roster lines, not the generation prompt."""
    yahoo = FakeYahoo(
        search_results={n: [make_player(n)] for n in ("LeBron James", "Jayson Tatum")},
        roster=[make_player("Existing Starter")],
    )

    assert list(_context(yahoo).roster_lines) == ["Existing Starter"]


def test_a_roster_failure_fails_the_evaluation_rather_than_judging_without_it() -> None:
    """A trade is judged against the roster it changes; without it the answer is to a different question."""
    yahoo = FakeYahoo(
        search_results={n: [make_player(n)] for n in ("LeBron James", "Jayson Tatum")},
        roster=[make_player("Existing Starter")],
        roster_error=YahooUnavailableError("yahoo hiccup"),
    )

    with pytest.raises(YahooUnavailableError):
        _context(yahoo)


# ── the trade market ────────────────────────────────────────────────────

FEBRUARY = [date(2026, 2, d) for d in range(9, 16)]


def _market_league(scoring_type: str = ONE_WIN, current: int | None = 5) -> YahooLeague:
    return YahooLeague(
        league_key="466.l.1", name="One", current_week=current, start_week=1, end_week=20, scoring_type=scoring_type
    )


def _market_yahoo(**kwargs: Any) -> FakeYahoo:
    """You hold two starters and a third on the same nights; they hold one who plays the nights you field nobody."""
    yahoo = FakeYahoo(
        roster=[
            make_player("Mine One", team="LAL", key="m1", selected_position="PF"),
            make_player("Mine Two", position="C", team="LAL", key="m2", selected_position="C"),
            make_player("Mine Three", team="LAL", key="m3", selected_position="BN"),
        ],
        **kwargs,
    )
    yahoo.others = {"t.2": [make_player("Their One", team="BOS", key="b1", selected_position="PF")]}
    yahoo.slots = {"PF": 1, "C": 1, "BN": 2, "IL": 1}
    yahoo.trade_end = date(2099, 2, 25)
    return yahoo


MARKET_FORM = {
    "Mine One": {"pts": 30, "blk": 2},
    "Mine Two": {"pts": 30, "blk": 2},
    "Mine Three": {"pts": 20, "blk": 1},
    "Their One": {"pts": 15, "blk": 1},
}


def _played(**box: float) -> PlayerStats:
    games = [NBAGameLog(player_id="p", date=f"2026-01-{i + 1:02d}", opponent="BOS", stats=box) for i in range(10)]
    return PlayerStats(recent=RecentForm(games=10, line=nine_cat(games)))


def _market_nba() -> FakeNBA:
    slate = [ScheduledGame(week=0, date=day.isoformat(), home="LAL", away="NYK") for day in FEBRUARY[:3]] + [
        ScheduledGame(week=0, date=day.isoformat(), home="BOS", away="MIA") for day in FEBRUARY[3:6]
    ]
    form = {name: _played(**box) for name, box in MARKET_FORM.items()}
    return FakeNBA(stats=form, slate=slate, games={"LAL": 3, "BOS": 3})


def _trade_market(
    yahoo: FakeYahoo, league: YahooLeague | None = None, untouchable: FakeUntouchable | None = None
) -> TradeMarket | None:
    return nba_provider(
        yahoo, nba=_market_nba(), league=league or _market_league(), untouchable=untouchable
    ).trade_market("")


def test_a_one_win_category_league_is_searched_in_categories_up_to_its_deadline() -> None:
    market = _trade_market(_market_yahoo())

    assert market is not None
    assert (market.measure, market.deadline) == ("categories", date(2099, 2, 25))
    assert {t.team_id for t in market.season.teams} == {"t.1", "t.2"}
    assert market.season.fixtures and all(f.chances is not None for f in market.season.fixtures)


def test_a_category_leagues_odds_are_each_of_its_categories_by_its_own_name() -> None:
    yahoo = _market_yahoo()
    provider = nba_provider(yahoo, nba=_market_nba(), league=_market_league())

    found = provider.category_odds("")

    assert list(found) == [c.name for c in yahoo.settings().categories]
    assert all(0.0 <= chance <= 1.0 for chance in found.values())


def test_the_season_simulated_is_the_one_the_trades_are_priced_on_past_the_deadline_too() -> None:
    yahoo = _market_yahoo()
    yahoo.trade_end = date(2020, 1, 1)

    season = nba_provider(yahoo, nba=_market_nba(), league=_market_league()).season_input("")

    assert season is not None
    assert {t.team_id for t in season.teams} == {"t.1", "t.2"}
    assert season.fixtures and all(f.chances is not None for f in season.fixtures)


def test_a_league_counting_every_category_is_not_simulated_as_one_result_a_week() -> None:
    provider = nba_provider(_market_yahoo(), nba=_market_nba(), league=_market_league("head"))

    assert provider.season_input("") is None


def test_a_closed_regular_season_has_no_season_to_simulate() -> None:
    provider = nba_provider(_market_yahoo(), nba=_market_nba(), league=_market_league(current=19))

    assert provider.season_input("") is None


def test_a_points_league_has_no_category_odds() -> None:
    provider = nba_provider(
        _market_yahoo(weights={POINTS_STAT: 1.0}), nba=_market_nba(), league=_market_league("headpoint")
    )

    assert provider.category_odds("") == {}


def test_a_closed_league_has_no_category_odds() -> None:
    provider = nba_provider(_market_yahoo(), nba=_market_nba(), league=_market_league(current=19))

    assert provider.category_odds("") == {}


def test_a_build_punting_every_category_finds_no_trade_your_weeks_gain_on() -> None:
    yahoo = _market_yahoo()
    provider = nba_provider(yahoo, nba=_market_nba(), league=_market_league())
    every = Build(punted=[c.name for c in yahoo.settings().categories])

    market = provider.trade_market("", build=every)

    assert market is not None and market.options == ()
    assert provider.shop_market("", "m3", build=every) is not None


def test_a_points_league_is_searched_in_its_fantasy_points() -> None:
    market = _trade_market(_market_yahoo(weights={POINTS_STAT: 1.0}), _market_league("headpoint"))

    assert market is not None and market.measure == "points"
    assert market.season.scoring


def test_a_trade_both_sides_gain_on_is_found_from_the_leagues_own_rosters() -> None:
    market = _trade_market(_market_yahoo(weights={POINTS_STAT: 1.0}), _market_league("headpoint"))

    assert market is not None
    assert [(o.giving, o.receiving) for o in market.options][:1] == [(("Mine Three (PF)",), ("Their One (PF)",))]


def test_an_untouchable_player_is_never_given_away() -> None:
    mine = _trade_market(_market_yahoo(weights={POINTS_STAT: 1.0}), _market_league("headpoint"))
    assert mine is not None
    [given, *_] = mine.options[0].giving_ids

    market = _trade_market(
        _market_yahoo(weights={POINTS_STAT: 1.0}), _market_league("headpoint"), FakeUntouchable(given)
    )

    assert market is not None
    assert not any(given in o.giving_ids for o in market.options)


def _offer_market(yahoo: FakeYahoo, *give: str, get: str = "b1") -> TradeMarket | None:
    offered = Offer(team_id="t.2", giving_ids=list(give), receiving_ids=[get])
    return nba_provider(yahoo, nba=_market_nba(), league=_market_league()).offer_market("", offered)


def test_an_offer_is_priced_in_each_category_from_the_leagues_own_rosters() -> None:
    market = _offer_market(_market_yahoo(), "m1")

    assert market is not None and market.measure == "categories"
    [option] = market.options
    assert (option.giving, option.receiving) == (("Mine One (PF)",), ("Their One (PF)",))
    assert option.fit and all(0 <= line.before <= 1 for line in option.fit)


def test_an_offer_is_countered_from_the_leagues_own_rosters_leaving_untouchables_alone() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0})
    offered = Offer(team_id="t.2", giving_ids=["m3"], receiving_ids=["b1"])
    provider = nba_provider(
        yahoo, nba=_market_nba(), league=_market_league("headpoint"), untouchable=FakeUntouchable("m1")
    )

    market = provider.counter_market("", offered)

    assert market is not None
    assert not any("m1" in o.giving_ids for o in market.options)


def test_a_player_is_shopped_from_the_leagues_own_rosters_each_trade_giving_him() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0})
    provider = nba_provider(yahoo, nba=_market_nba(), league=_market_league("headpoint"))

    market = provider.shop_market("", "m3")

    assert market is not None and market.options
    assert all("m3" in o.giving_ids for o in market.options)


def test_past_the_trade_deadline_no_player_is_shopped() -> None:
    yahoo = _market_yahoo()
    yahoo.trade_end = date(2020, 2, 25)

    assert nba_provider(yahoo, nba=_market_nba(), league=_market_league()).shop_market("", "m1") is None


def test_past_the_trade_deadline_no_offer_is_priced() -> None:
    yahoo = _market_yahoo()
    yahoo.trade_end = date(2020, 2, 25)

    assert _offer_market(yahoo, "m1") is None


def test_past_the_trade_deadline_there_is_no_market() -> None:
    yahoo = _market_yahoo()
    yahoo.trade_end = date(2020, 2, 25)

    assert _trade_market(yahoo) is None


def test_past_the_trade_deadline_the_category_odds_still_read_the_weeks_left() -> None:
    yahoo = _market_yahoo()
    yahoo.trade_end = date(2020, 2, 25)
    provider = nba_provider(yahoo, nba=_market_nba(), league=_market_league())

    assert list(provider.category_odds("")) == [c.name for c in yahoo.settings().categories]


def test_a_league_counting_every_category_still_has_category_odds() -> None:
    provider = nba_provider(_market_yahoo(), nba=_market_nba(), league=_market_league("head"))

    assert provider.category_odds("")


def test_a_best_game_league_has_no_category_odds() -> None:
    yahoo = _market_yahoo()
    yahoo.best_game = True

    with pytest.raises(UnsupportedError):
        nba_provider(yahoo, nba=_market_nba(), league=_market_league()).category_odds("")


def test_between_seasons_and_in_the_playoffs_there_is_no_market() -> None:
    assert _trade_market(_market_yahoo(), _market_league(current=None)) is None
    assert _trade_market(_market_yahoo(), _market_league(current=19)) is None


def test_a_season_without_this_weeks_matchup_has_no_market() -> None:
    assert _trade_market(_market_yahoo(matchup_dates=None)) is None


@pytest.mark.parametrize(
    ("scoring_type", "weights", "best_game"),
    [("head", None, False), ("headpoint", None, False), (ONE_WIN, None, True)],
    ids=["every category counts", "points without weights", "best game only"],
)
def test_a_league_the_season_cannot_settle_one_result_a_week_for_is_refused(
    scoring_type: str, weights: dict[str, float] | None, best_game: bool
) -> None:
    yahoo = _market_yahoo(weights=weights)
    yahoo.best_game = best_game

    with pytest.raises(UnsupportedError):
        _trade_market(yahoo, _market_league(scoring_type))


def test_trades_are_still_priced_when_the_wire_will_not_load() -> None:
    yahoo = _market_yahoo()
    yahoo.wire_error = YahooUnavailableError("down")

    with capture_logs(YAHOO_LOGGER, logging.WARNING) as logs:
        market = _trade_market(yahoo)

    assert market is not None
    assert len(logs.at(logging.WARNING)) == 1


def test_a_trade_is_priced_with_the_clubs_stories_of_both_sides() -> None:
    from datetime import UTC, datetime

    from support.espn import FakeESPN

    from thefrontoffice.adapters.outbound.platforms.espn.types import NewsArticle

    story = NewsArticle(article_id="1", published=datetime.now(UTC), headline="Lakers fire coach JJ Redick")
    yahoo = _yahoo_with("Giving Guy")

    context = nba_provider(yahoo, espn=FakeESPN(news={"LAL": [story]})).build_trade_context(
        "", TradeProposal(giving=["Giving Guy"], receiving=[])
    )

    assert context.prompt.count(story.headline) == 1 and story.headline in context.situation


def test_a_return_in_doubt_is_priced_a_week_later_and_a_firm_one_as_reported() -> None:
    today = date(2026, 11, 24)
    firm, doubted_back, doubted_none = (make_player(n, key=n) for n in ("firm", "back", "none"))
    readings = {
        "firm": Reading(player=firm, line={}, per_game=1.0, games=1),
        "back": Reading(player=doubted_back, line={}, per_game=1.0, games=0, missed=5),
        "none": Reading(player=doubted_none, line={}, per_game=1.0, games=0, missed=4),
    }
    returns = {"firm": date(2026, 11, 27), "back": date(2026, 11, 27)}

    found = doubted(returns, readings, today)

    assert found == {
        "firm": date(2026, 11, 27),
        "back": date(2026, 11, 27) + DOUBT_DELAY,
        "none": today + DOUBT_DELAY,
    }


# ── your trades ─────────────────────────────────────────────────────────

TRADED = int(datetime(2026, 2, 10, 20, tzinfo=UTC).timestamp())
"""Noon on 10 February, Pacific: a game that night was played for the side he left."""


def _game(day: str, points: float) -> NBAGameLog:
    return NBAGameLog(player_id="p", date=day, opponent="BOS", stats={"pts": points})


def test_a_market_carries_how_managers_see_each_player_and_the_trades_the_league_completed() -> None:
    yahoo = _market_yahoo()
    yahoo.ranked = {
        "m1": YahooSignals("m1", original_rank=6, season_rank=21, average_pick=8.0),
        "b1": YahooSignals("b1", original_rank=53, season_rank=16, average_pick=85.0),
        "m3": YahooSignals("m3"),
    }
    gave = replace(_moved("m2", "Mine Two", "My Team", "Their Team"), source_key="t.1")
    got = replace(_moved("x9", "Gone Now", "Their Team", "My Team"), source_key="t.2")
    added = _moved("w1", "Wire One", "freeagents", "My Team")
    yahoo.moves = [
        YahooTransaction(kind="trade", timestamp=TRADED, players=(gave, got)),
        YahooTransaction(kind="add", timestamp=TRADED, players=(added,)),
    ]

    market = _trade_market(yahoo)

    assert market is not None and market.perceived is not None
    assert market.perceived.ranks == {"m1": 8.0, "b1": 53.0}
    assert market.perceived.completed == ((("m2",), ("x9",)),)
    assert market.perceived.rostered == 4 * 2  # four slots outside the injured one, two teams
    assert "x9" in yahoo.signalled[-1]


def test_a_market_is_read_on_weeks_alone_when_yahoos_figures_will_not_load() -> None:
    yahoo = _market_yahoo()
    yahoo.signals_error = YahooUnavailableError("down")
    yahoo.moves_error = YahooUnavailableError("down")

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        market = _trade_market(yahoo)

    assert market is not None and market.perceived is None
    assert len(logs.at(logging.WARNING)) == 2


def test_a_player_is_never_shopped_for_a_name_they_would_not_give_him_for() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0})
    yahoo.ranked = {"m3": YahooSignals("m3", original_rank=120), "b1": YahooSignals("b1", original_rank=2)}
    provider = nba_provider(yahoo, nba=_market_nba(), league=_market_league("headpoint"))

    market = provider.shop_market("", "m3")

    assert market is not None and market.options == ()


def _moved(key: str, name: str, source: str, destination: str) -> MovedPlayer:
    return MovedPlayer(key, name, "PF", "LAL", kind="trade", source=source, destination=destination)


def test_a_trade_you_made_is_logged_with_each_sides_games_since_in_the_leagues_points() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0})
    gave = _moved("m3", "Mine Three", "My Team", "Their Team")
    got = _moved("b1", "Their One", "Their Team", "My Team")
    yahoo.moves = [YahooTransaction(kind="trade", timestamp=TRADED, players=(gave, got))]
    logs = {
        "Mine Three": [_game("2026-02-09", 50.0), _game("2026-02-12", 12.0)],
        "Their One": [_game("2026-02-10", 40.0), _game("2026-02-11", 20.0), _game("2026-02-13", 25.0)],
    }

    log = nba_provider(yahoo, nba=FakeNBA(logs=logs), league=_market_league("headpoint")).trades_made("")

    [trade] = log.trades
    assert (log.measure, trade.team_id, trade.team) == ("points", "t.2", "Their Team")
    assert (trade.gave.players, trade.gave.scored, trade.gave.games) == (["Mine Three"], 12.0, 1)
    assert (trade.got.player_ids, trade.got.scored, trade.got.games) == (["b1"], 45.0, 2)


# ── how a move made has gone ────────────────────────────────────────────


def test_a_players_games_since_a_weeks_start_are_read_as_the_trade_log_reads_them() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0}, matchup_dates=(FEBRUARY[0], FEBRUARY[-1]))
    logs = {
        "Mine Three": [_game("2026-02-08", 50.0), _game("2026-02-09", 12.0), _game("2026-02-12", 8.0)],
        "Their One": [_game("2026-02-01", 40.0)],
    }

    found = nba_provider(yahoo, nba=FakeNBA(logs=logs), league=_market_league("headpoint")).scored_since(
        "", ["m3", "b1", "nobody"], 5
    )

    assert {key: stat.value for key, stat in found.items()} == {"m3": "20.0 pts in 2 games"}


def test_a_category_leagues_games_since_are_read_in_its_value() -> None:
    yahoo = _market_yahoo(matchup_dates=(FEBRUARY[0], FEBRUARY[-1]))
    nba = _market_nba()
    nba.logs = {
        "Mine Three": [NBAGameLog(player_id="p", date="2026-02-10", opponent="BOS", stats={"pts": 20, "blk": 1})]
    }

    found = nba_provider(yahoo, nba=nba, league=_market_league()).scored_since("", ["m3"], 5)

    assert found["m3"].value.endswith("value in 1 game")


def test_a_week_with_no_dates_has_nothing_to_read_since() -> None:
    logs = {"Mine Three": [_game("2026-02-10", 12.0)]}
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0}, matchup_dates=None)

    found = nba_provider(yahoo, nba=FakeNBA(logs=logs), league=_market_league("headpoint")).scored_since("", ["m3"], 5)

    assert found == {}


def test_moves_that_are_not_your_trades_are_not_logged() -> None:
    yahoo = _market_yahoo(weights={POINTS_STAT: 1.0})
    theirs = _moved("b1", "Their One", "Their Team", "Other")
    added = MovedPlayer("x", "Free One", "PF", "BOS", kind="add", source="freeagents", destination="My Team")
    yahoo.moves = [
        YahooTransaction(kind="trade", timestamp=TRADED, players=(theirs,)),
        YahooTransaction(kind="add", timestamp=TRADED, players=(added,)),
    ]

    assert nba_provider(yahoo, nba=FakeNBA(), league=_market_league("headpoint")).trades_made("").trades == []


def test_a_category_leagues_trade_is_logged_in_its_value_a_game() -> None:
    yahoo = _market_yahoo()
    yahoo.moves = [
        YahooTransaction(kind="trade", timestamp=TRADED, players=(_moved("m3", "Mine Three", "My Team", "Their Team"),))
    ]

    log = nba_provider(yahoo, nba=_market_nba(), league=_market_league()).trades_made("")

    assert log.measure == "value" and [t.gave.player_ids for t in log.trades] == [["m3"]]


# ── each team's needs ───────────────────────────────────────────────────


def _blocks_team(name: str, key: str, blocks: str, mine: bool = False) -> YahooTeam:
    """A team whose season totals are its blocks and its points, everyone level on points."""
    return replace(
        yahoo_team(name, key, rank=1, wins=3, losses=3, mine=mine),
        season={BLOCKS.yahoo_stat: blocks, POINTS.yahoo_stat: "1000"},
    )


def _needy_yahoo() -> FakeYahoo:
    """Four teams, yours the fewest blocks and the most; your third man on IL, back tomorrow, into a full roster."""
    yahoo = FakeYahoo(
        roster=[
            make_player("Mine One", team="LAL", key="m1", selected_position="PF"),
            make_player("Mine Two", position="C", team="LAL", key="m2", selected_position="C"),
            make_player("Mine Three", team="LAL", key="m3", selected_position="IL", status="O"),
        ],
        teams=[
            _blocks_team("My Team", "t.1", "40", mine=True),
            _blocks_team("Their Team", "t.2", "100"),
            _blocks_team("Third", "t.3", "100"),
            _blocks_team("Fourth", "t.4", "100"),
        ],
    )
    yahoo.slots = {"PF": 1, "C": 1, "IL": 1}
    return yahoo


def test_each_team_is_read_for_the_categories_it_is_short_of_and_its_returns_with_no_room() -> None:
    back = datetime.now(PACIFIC).date() + timedelta(days=1)
    hurt = InjuryReport(name="Mine Three", club="LAL", status="Out", updated=datetime.now(UTC), returns=back)

    [mine, *others] = nba_provider(_needy_yahoo(), espn=FakeESPN(injuries=[hurt])).team_needs("")

    assert (mine.team_id, mine.is_mine, mine.format, mine.weak) == ("t.1", True, "categories", [BLOCKS.label])
    assert [p.player_id for p in mine.crunch] == ["m3"]
    assert {t.team_id for t in others} == {"t.2", "t.3", "t.4"}
    assert all(not t.weak and not t.crunch for t in others)
    assert mine.fewer_wins == [TURNOVERS.label]


def test_a_points_league_names_no_category_need() -> None:
    yahoo = _needy_yahoo()
    yahoo.weights = {POINTS_STAT: 1.0}

    needs = nba_provider(yahoo, league=_market_league("headpoint")).team_needs("")

    assert all(t.format == "points" and not t.weak and not t.fewer_wins for t in needs)


def test_a_points_league_is_short_of_the_positions_its_players_score_least_at_against_the_league() -> None:
    yahoo = _needy_yahoo()
    yahoo.weights = {POINTS_STAT: 1.0}
    yahoo.roster_players = [
        make_player("My Guard", position="PG", key="m1", selected_position="PG"),
        make_player("My Big", position="C", key="m2", selected_position="C"),
        make_player("My Hurt Guard", position="PG", key="m3", selected_position="IL"),
    ]
    yahoo.others = {
        key: [
            make_player(f"{key} Guard", position="PG", selected_position="PG"),
            make_player(f"{key} Big", position="C", selected_position="C"),
        ]
        for key in ("t.2", "t.3", "t.4")
    }
    form = {"My Guard": 10, "My Big": 50, "My Hurt Guard": 60}
    form |= {f"{key} {role}": 30 for key in ("t.2", "t.3", "t.4") for role in ("Guard", "Big")}
    nba = FakeNBA(stats={name: _played(pts=pts) for name, pts in form.items()})

    [mine, *others] = nba_provider(yahoo, nba=nba, league=_market_league("headpoint")).team_needs("")

    assert (mine.format, mine.weak, mine.spare) == ("points", ["PG"], ["C"])
    assert all((t.weak, t.spare) == (["C"], ["PG"]) for t in others)


def _window(yahoo: FakeYahoo, league: YahooLeague | None = None) -> TradeWindow:
    return nba_provider(yahoo, nba=_market_nba(), league=league or _market_league()).trade_window("")


def test_the_window_is_read_off_the_leagues_settings_and_its_week() -> None:
    passed = _market_yahoo()
    passed.trade_end = date(2020, 2, 25)

    assert _window(passed) == TradeWindow(open=False, closed_because="deadline_passed", deadline=date(2020, 2, 25))
    assert _window(_market_yahoo()).open
    assert _window(_market_yahoo(), _market_league(current=None)).closed_because == "no_season"
    assert _window(_market_yahoo(), _market_league(current=19)).closed_because == "season_over"


def test_a_leagues_perceived_market_carries_each_names_age_and_return_and_each_teams_needs() -> None:
    from thefrontoffice.adapters.outbound.platforms.sleeper.types import PlayerMeta

    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6), "b1": YahooSignals("b1", original_rank=53)}
    nba = _market_nba()
    nba.profiles = {"Mine One": PlayerMeta(player_id="s1", name="Mine One", age=22)}
    ranks = FakeRankLog()

    market = nba_provider(yahoo, nba=nba, league=_market_league(), ranks=ranks).perceived_market("")

    assert market is not None and market.ranks == {"m1": 6.0, "b1": 53.0}
    assert market.factors["m1"].age == 22 and market.factors["b1"].age is None
    assert set(market.needs) == {"t.1", "t.2"} and market.weeks_left > 0
    assert ranks.kept  # today's ranks kept for the trades to come


def test_espns_report_on_every_rostered_player_is_kept_for_today() -> None:
    today = datetime.now(PACIFIC).date()
    back = today + timedelta(days=10)
    hurt = InjuryReport(name="Mine One", club="LAL", status="Out", updated=datetime.now(UTC), returns=back)
    unrostered = InjuryReport(name="Nobody Here", club="LAL", status="Out", updated=datetime.now(UTC))
    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6)}
    ranks = FakeRankLog()

    nba_provider(
        yahoo, espn=FakeESPN(injuries=[hurt, unrostered]), league=_market_league(), ranks=ranks
    ).perceived_market("")

    assert ranks.reported[("espn:466.l.1", today)] == {"m1": Reported("Out", back)}


def test_the_offers_waiting_on_you_are_watched_and_one_answered_the_other_way_reads_as_countered() -> None:
    today = datetime.now(PACIFIC).date()
    offers = FakeOfferLog({"466.l.1": [Offered("pt.1", (("m1",), ("b1",)), ("t.1", "t.2"), today)]})
    yahoo = _market_yahoo()
    yahoo.waiting = [
        YahooTransaction(
            kind="pending_trade",
            timestamp=0,
            key="pt.2",
            proposer="t.2",
            players=(
                MovedPlayer("b1", "Their One", "PF", "BOS", "pending_trade", "Their Team", "My Team", source_key="t.2"),
                MovedPlayer("m2", "Mine Two", "C", "LAL", "pending_trade", "My Team", "Their Team", source_key="t.1"),
            ),
        )
    ]

    waiting = nba_provider(yahoo, league=_market_league(), offers=offers).watch_offers("")

    assert waiting == 1
    assert {offer.key: offer.status for offer in offers.offers("466.l.1")} == {"pt.1": "countered", "pt.2": "pending"}


def test_names_are_priced_without_needs_or_ages_that_will_not_load() -> None:
    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6)}
    yahoo.standings_error = YahooUnavailableError("down")
    nba = _market_nba()

    nba.profile_error = YahooUnavailableError("down")

    with capture_logs(trading.__name__, logging.WARNING) as logs:
        market = trading.perceived_market(nba_provider(yahoo, nba=nba).feeds, yahoo, _market_league(), FakeRankLog())

    assert market is not None and market.needs == {} and market.factors["m1"].age is None
    assert len(logs.at(logging.WARNING)) == 1


def _traded(day: date) -> YahooTransaction:
    at = int(datetime(day.year, day.month, day.day, 12, tzinfo=PACIFIC).astimezone(UTC).timestamp())
    moved = (
        MovedPlayer("m1", "Mine One", "PF", "LAL", "trade", "My Team", "Their Team", source_key="t.1"),
        MovedPlayer("b1", "Bo One", "PF", "LAL", "trade", "Their Team", "My Team", source_key="t.2"),
    )
    return YahooTransaction(kind="trade", timestamp=at, players=moved)


def test_a_renewed_leagues_earlier_seasons_come_with_its_market_each_found_in_its_seasons_leagues() -> None:
    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6)}
    yahoo.moves = [_traded(date(2026, 2, 20))]
    season = YahooNBAProvider.season_year()
    current = replace(_market_league(), renew="4657")  # as Yahoo's '465_7' reads, a number
    last = YahooLeague(league_key="465.l.7", name="One", current_week=20, start_week=1, end_week=20, renew="454_3")
    auth = FakeYahooAuth(
        [current],
        seasons={season - 1: [last, _market_league()], season - 2: YahooUnavailableError("down")},
    )

    with capture_logs(provider_module.__name__, logging.WARNING) as logs:
        market = nba_provider(yahoo, nba=_market_nba(), auth=auth).perceived_market("")

    assert market is not None and [found.completed for found in market.earlier] == [((("m1",), ("b1",)),)]
    assert [searched for _, searched in auth.searches] == [season, season - 1, season - 2]
    assert logs.at(logging.WARNING)


def test_a_league_renewing_none_reads_no_earlier_season() -> None:
    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6)}
    auth = FakeYahooAuth([_market_league()])

    market = nba_provider(yahoo, nba=_market_nba(), auth=auth).perceived_market("")

    assert market is not None and market.earlier == ()
    assert len(auth.searches) == 1


def test_a_renewed_league_its_last_season_does_not_list_reads_no_earlier_season() -> None:
    yahoo = _market_yahoo()
    yahoo.ranked = {"m1": YahooSignals("m1", original_rank=6)}
    current = replace(_market_league(), renew="465_7")
    auth = FakeYahooAuth([current], seasons={YahooNBAProvider.season_year() - 1: [_market_league()]})

    market = nba_provider(yahoo, nba=_market_nba(), auth=auth).perceived_market("")

    assert market is not None and market.earlier == ()


def test_a_leagues_market_without_yahoos_ranks_reads_no_earlier_season() -> None:
    yahoo = _market_yahoo()
    yahoo.signals_error = YahooUnavailableError("down")
    auth = FakeYahooAuth([replace(_market_league(), renew="465_7")])

    assert nba_provider(yahoo, nba=_market_nba(), auth=auth).perceived_market("") is None
