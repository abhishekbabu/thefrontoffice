"""Tests for finding trades worth offering: `nfl/market.py`."""

from dataclasses import replace
from datetime import date

import pytest
from support.nfl import SLEEPER_USER_ID, SLUMPING_TE, FakeSleeper, game_line, nfl_provider, proj, sched, slumping
from support.stores import FakeRankLog, FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.nfl.market import slumped
from thefrontoffice.adapters.outbound.competitions.worth import SLUMP_LABEL
from thefrontoffice.adapters.outbound.platforms.sleeper.types import PlayerMeta, SleeperMatchup, SleeperRoster
from thefrontoffice.domain.errors import PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import Offer, TradeMarket, TradeOption, TradeWindow
from thefrontoffice.domain.ports import PerceivedMarketProvider

# You hold two quarterbacks and no receiver; they hold receivers and no quarterback.
PROJECTIONS = {
    "qb1": proj("qb1", "Star QB", "QB", 22.0),
    "qb2": proj("qb2", "Spare QB", "QB", 15.0),
    "rb1": proj("rb1", "Good RB", "RB", 18.0),
    "wr1": proj("wr1", "Top WR", "WR", 14.0),
    "wr2": proj("wr2", "Next WR", "WR", 12.0),
    "wr3": proj("wr3", "Third WR", "WR", 10.0),
    "k1": proj("k1", "Big Leg", "K", 9.0),
    "k2": proj("k2", "Short Leg", "K", 7.0),
}


def _client(week: int = 7, deadline: int = 11, playoff_teams: int = 1, **mine: list[str]) -> FakeSleeper:
    client = FakeSleeper(
        projections=PROJECTIONS,
        rosters=[
            SleeperRoster(
                roster_id=1,
                owner_id=SLEEPER_USER_ID,
                player_ids=["qb1", "qb2", "rb1", "k2"],
                starter_ids=["qb1", "rb1"],
                reserve_ids=mine.get("reserve", []),
                wins=3,
            ),
            SleeperRoster(
                roster_id=2, owner_id="user-2", player_ids=["wr1", "wr2", "wr3", "k1"], starter_ids=[], wins=3
            ),
        ],
        matchups=[SleeperMatchup(roster_id=1, matchup_id=1), SleeperMatchup(roster_id=2, matchup_id=1)],
    )
    client.players_catalog = {
        pid: PlayerMeta(player_id=pid, name=p.name, position=p.position) for pid, p in PROJECTIONS.items()
    }
    client.week = week
    client.league = replace(client.league, playoff_teams=playoff_teams, playoff_week_start=10, trade_deadline=deadline)
    return client


def _add(client: FakeSleeper, pid: str, name: str, position: str, points: float) -> None:
    """A player the platform knows and projects; on nobody's roster unless a test puts him there."""
    client.players_catalog = {
        **(client.players_catalog or {}),
        pid: PlayerMeta(player_id=pid, name=name, position=position),
    }
    client.projections = {**client.projections, pid: proj(pid, name, position, points)}


def _market(client: FakeSleeper, untouchable: FakeUntouchable | None = None) -> TradeMarket:
    market = nfl_provider(client, untouchable=untouchable).trade_market("L1")
    assert market is not None
    return market


def test_a_spare_at_one_position_is_offered_for_what_they_have_at_another() -> None:
    best, *_ = _market(_client()).options

    assert (best.giving, best.receiving, best.team_id) == (("Spare QB (QB)",), ("Top WR (WR)",), "2")
    assert best.points > 0 and best.their_points > 0


def test_a_trade_names_its_players_by_id_too_in_the_same_order() -> None:
    best, *_ = _market(_client()).options

    assert (best.giving_ids, best.receiving_ids) == (("qb2",), ("wr1",))


def test_every_trade_offered_helps_your_lineup_and_the_best_for_you_comes_first() -> None:
    options = _market(_client()).options

    assert options and all(o.points > 0 for o in options)
    assert [o.points for o in options] == sorted((o.points for o in options), reverse=True)


def test_a_trade_rescores_both_teams_from_the_week_after_this_one() -> None:
    """It lands after the league's review, by which time this week's lineups are set."""
    option, *_ = _market(_client()).options

    assert {(row.team_id, row.week) for row in option.scoring} == {(t, w) for t in ("1", "2") for w in (8, 9)}


def test_a_kicker_is_never_traded_for() -> None:
    """Both sides stream one from the wire, so the better kicker is not on offer."""
    options = _market(_client()).options

    assert not any("(K)" in name for option in options for name in option.giving + option.receiving)


def test_a_player_in_injured_reserve_is_not_offered() -> None:
    options = _market(_client(reserve=["qb2"])).options

    assert not any("Spare QB (QB)" in option.giving for option in options)


def test_an_untouchable_player_is_never_given_away() -> None:
    options = _market(_client(), FakeUntouchable("qb2")).options

    assert not any("qb2" in option.giving_ids for option in options)


def test_a_trade_that_does_nothing_for_their_lineup_is_still_found_and_says_so() -> None:
    """Whether they take it depends on whether they are still chasing a place, which the season engine knows."""
    client = _client()
    # With a quarterback of their own, your spare does nothing for them.
    client.rosters[1] = replace(client.rosters[1], player_ids=[*client.rosters[1].player_ids, "qb9"])
    _add(client, "qb9", "Their QB", "QB", 20.0)

    spare = [o for o in _market(client).options if o.giving == ("Spare QB (QB)",)]

    assert spare and all(o.their_points <= 0 for o in spare)


def test_a_player_in_their_reserve_slot_does_not_fill_their_lineup() -> None:
    """Their quarterback is on injured reserve, so your spare one still starts for them."""
    client = _client()
    client.rosters[1] = replace(
        client.rosters[1], player_ids=[*client.rosters[1].player_ids, "qb9"], reserve_ids=["qb9"]
    )
    _add(client, "qb9", "Their QB", "QB", 20.0)

    assert any(option.giving == ("Spare QB (QB)",) and option.their_points > 0 for option in _market(client).options)


def test_past_the_deadline_there_is_no_market() -> None:
    assert nfl_provider(_client(week=8, deadline=7)).trade_market("L1") is None


def test_the_last_week_before_the_playoffs_has_nothing_left_for_a_trade_to_change() -> None:
    assert nfl_provider(_client(week=9)).trade_market("L1") is None


def test_a_trade_worth_far_less_than_it_costs_them_is_not_offered() -> None:
    """A quarterback nearly as good sits on the wire, so your spare is worth a point a week, not a top receiver."""
    client = _client()
    _add(client, "qb8", "Wire QB", "QB", 14.0)

    assert not any(option.giving == ("Spare QB (QB)",) for option in _market(client).options)


def test_a_trade_giving_far_more_than_it_gets_is_not_offered() -> None:
    """Your spare is worth 15 a week: a 14 is near enough for it, a 10 is giving a third of him away."""
    got = {o.receiving for o in _market(_client()).options if o.giving == ("Spare QB (QB)",)}

    assert ("Top WR (WR)",) in got
    assert ("Third WR (WR)",) not in got


# ── two for one ─────────────────────────────────────────────────────────


def _star_on_offer() -> FakeSleeper:
    """They hold a receiver worth more than any one player of yours, and you hold two who come near him together."""
    client = _client()
    _add(client, "wr0", "Star WR", "WR", 30.0)
    _add(client, "rb2", "Spare RB", "RB", 16.0)
    client.rosters[0] = replace(client.rosters[0], player_ids=[*client.rosters[0].player_ids, "rb2"])
    client.rosters[1] = replace(client.rosters[1], player_ids=[*client.rosters[1].player_ids, "wr0"])
    return client


def _for_the_star(client: FakeSleeper) -> dict[tuple[str, ...], TradeOption]:
    return {o.giving: o for o in _market(client).options if o.receiving == ("Star WR (WR)",)}


def test_two_for_one_is_offered_where_no_one_player_is_enough() -> None:
    star = _for_the_star(_star_on_offer())

    assert star and all(len(giving) == 2 for giving in star)
    assert ("Spare QB (QB)", "Spare RB (RB)") in star


def test_two_for_one_is_not_offered_where_one_would_do() -> None:
    """Throwing in a second player for a trade one already makes fair is giving him away."""
    options = _market(_client()).options

    assert not any(len(o.giving) > 1 and o.receiving == ("Next WR (WR)",) for o in options)


def test_the_spot_two_for_one_frees_names_the_free_agent_who_helps_most() -> None:
    client = _star_on_offer()
    _add(client, "rb9", "Wire RB", "RB", 9.0)

    options = _market(client).options

    assert {o.pickup for o in options if len(o.giving) == 2} == {"Wire RB (RB)"}
    assert all(o.pickup == "" for o in options if len(o.giving) == 1)


def test_the_free_agent_is_named_but_not_counted_in_what_the_trade_is_worth() -> None:
    """A drop could open the spot anyway, so the pickup is not something only the trade allows."""
    client = _star_on_offer()
    _add(client, "rb9", "Wire RB", "RB", 9.0)

    before, after = _for_the_star(_star_on_offer()), _for_the_star(client)

    # A running back on the wire also makes yours worth less to them, so compare the offers both find.
    both = before.keys() & after.keys()
    assert both and all(after[g].points == before[g].points for g in both)


# ── the playoff weeks ───────────────────────────────────────────────────


def test_a_trade_says_what_it_does_to_your_lineup_in_the_playoff_weeks() -> None:
    best, *_ = _market(_client(playoff_teams=4)).options

    assert best.playoff_points is not None and best.playoff_points > 0


def test_the_playoff_weeks_never_enter_the_season_simulated_for_the_table() -> None:
    option, *_ = _market(_client(playoff_teams=4)).options

    assert {row.week for row in option.scoring} == {8, 9}


def test_the_market_counts_the_weeks_a_trade_changes_on_each_side_of_the_playoffs() -> None:
    """Weeks 8 and 9 before the playoffs; two rounds of four teams, weeks 10 and 11."""
    market = _market(_client(playoff_teams=4))

    assert (market.regular_weeks, market.playoff_weeks) == (2, 2)


def test_playoff_weeks_nobody_has_projected_yet_leave_the_playoff_figure_out() -> None:
    client = _client(playoff_teams=4)
    client.weekly_projections = {10: {}, 11: {}}

    market = _market(client)
    assert all(o.playoff_points is None for o in market.options)
    assert market.playoff_weeks == 0


def test_a_league_whose_playoffs_are_one_round_still_prices_them() -> None:
    """Two teams, one week of playoffs: the bracket is the final."""
    best, *_ = _market(_client(playoff_teams=2)).options

    assert best.playoff_points is not None


# ── form ────────────────────────────────────────────────────────────────


def _hot(client: FakeSleeper, pid: str, points: float) -> FakeSleeper:
    """He has scored `points` in every game this season, whatever he is projected."""
    client.game_lines = [
        game_line(pid, week, off_snp=50, tm_off_snp=60, rec_tgt=8, pts_ppr=points) for week in range(1, client.week)
    ]
    return client


def _top_wr(market: TradeMarket) -> TradeOption:
    return next(o for o in market.options if o.receiving == ("Top WR (WR)",))


def test_a_player_scoring_past_his_projection_is_priced_by_his_games_and_says_so() -> None:
    plain, hot = _top_wr(_market(_client())), _top_wr(_market(_hot(_client(), "wr1", 24.0)))

    assert hot.points > plain.points
    [line] = hot.form
    assert line.label == "Top WR" and "projected 14.0" in line.value
    assert not plain.form


def test_the_season_a_trade_is_measured_against_is_priced_by_form_too() -> None:
    """A league priced by projection and a trade by form would credit the trade with the difference."""

    def theirs(market: TradeMarket) -> float:
        return next(row.mean for row in market.season.scoring if (row.team_id, row.week) == ("2", 8))

    assert theirs(_market(_hot(_client(), "wr1", 24.0))) > theirs(_market(_client()))


# ── who starts ──────────────────────────────────────────────────────────


def _backup_qb_on_offer(roster_positions: list[str] | None = None) -> FakeSleeper:
    """You start one quarterback every week and have receivers to spare; they hold one who would sit behind yours."""
    client = _client()
    _add(client, "wr4", "Bench WR", "WR", 9.5)
    _add(client, "wr5", "Last WR", "WR", 9.0)
    _add(client, "qb7", "Backup QB", "QB", 11.0)
    client.rosters[0] = replace(client.rosters[0], player_ids=["qb1", "rb1", "k2", "wr1", "wr2", "wr3", "wr4", "wr5"])
    client.rosters[1] = replace(client.rosters[1], player_ids=["qb2", "qb7", "k1"])
    if roster_positions is not None:
        client.league = replace(client.league, roster_positions=roster_positions)
    return client


def _for_the_backup(client: FakeSleeper) -> list[TradeOption]:
    return [o for o in _market(client).options if o.receiving == ("Backup QB (QB)",)]


def test_a_player_who_would_sit_on_your_bench_is_not_traded_for() -> None:
    """Cover for the weeks your quarterback misses is not worth a receiver: the trade must bring in a starter."""
    assert not _for_the_backup(_backup_qb_on_offer())


def test_a_second_quarterback_is_traded_for_where_a_superflex_starts_him() -> None:
    superflex = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX", "K", "DEF", "BN", "BN"]

    assert _for_the_backup(_backup_qb_on_offer(superflex))


def test_a_slumping_starter_is_labelled_for_a_trade_as_the_week_plan_labels_him() -> None:
    state = nfl_provider(slumping(SLUMP_STREAMER))._week("L1")

    labels = slumped(state, [SLUMPING_TE.player_id, "fa"])

    assert set(labels) == {SLUMPING_TE.player_id}
    assert labels[SLUMPING_TE.player_id].startswith(SLUMP_LABEL)


SLUMP_STREAMER = proj("fa", "Aj Streamer", "TE", 7.0, team="SEA", opp="ARI")


# ── an offer received ───────────────────────────────────────────────────


def _offered(client: FakeSleeper, give: list[str], get: list[str], team: str = "2") -> TradeOption:
    market = nfl_provider(client).offer_market("L1", Offer(team_id=team, giving_ids=give, receiving_ids=get))
    assert market is not None
    [option] = market.options
    return option


def test_an_offer_is_priced_as_the_search_prices_the_same_trade() -> None:
    best, *_ = _market(_client()).options

    assert _offered(_client(), ["qb2"], ["wr1"]) == best


def test_an_offer_is_priced_however_bad_it_is_for_you() -> None:
    """Your quarterback and back for their third receiver: no search offers it; an offer is priced."""
    option = _offered(_client(), ["qb1", "rb1"], ["wr3"])

    assert option.points < 0 and option.fit == ()
    assert option.receiving == ("Third WR (WR)",)


def test_an_offer_of_two_for_your_one_moves_both() -> None:
    option = _offered(_client(), ["qb2"], ["wr1", "wr2"])

    assert option.receiving_ids == ("wr1", "wr2") and option.points > 0


def test_an_offer_from_no_other_roster_is_refused() -> None:
    for team in ("9", "1"):
        with pytest.raises(TeamNotFoundError):
            _offered(_client(), ["qb2"], ["wr1"], team=team)


def test_an_offer_naming_a_player_on_the_wrong_side_is_refused_naming_him() -> None:
    with pytest.raises(PlayerNotFoundError) as refused:
        _offered(_client(), ["wr1"], ["qb2"])

    assert refused.value.names == ["wr1", "qb2"]


def test_past_the_deadline_no_offer_is_priced() -> None:
    offered = Offer(team_id="2", giving_ids=["qb2"], receiving_ids=["wr1"])

    assert nfl_provider(_client(week=12)).offer_market("L1", offered) is None


# ── countering an offer ─────────────────────────────────────────────────


def _countered(client: FakeSleeper, untouchable: FakeUntouchable | None = None) -> TradeMarket:
    """Countering their third receiver for your spare quarterback."""
    offered = Offer(team_id="2", giving_ids=["qb2"], receiving_ids=["wr3"])
    market = nfl_provider(client, untouchable=untouchable).counter_market("L1", offered)
    assert market is not None
    return market


def test_an_offer_is_countered_with_an_add_on_or_a_two_for_two_that_helps_your_lineup() -> None:
    options = _countered(_client()).options

    assert options and all(o.points > 0 or (o.playoff_points or 0) > 0 for o in options)
    assert all("qb2" in o.giving_ids and "wr3" in o.receiving_ids for o in options)
    assert any(len(o.receiving_ids) == 2 for o in options)


def test_a_counter_says_how_it_moves_the_other_sides_lineup_at_each_position() -> None:
    option, *_ = _countered(_client()).options

    moved = dict(option.their_margins)
    assert moved["QB"] > 0


def test_no_counter_gives_an_untouchable() -> None:
    options = _countered(_client(), FakeUntouchable("rb1")).options

    assert not any("rb1" in o.giving_ids for o in options)


def test_past_the_deadline_no_counter_is_searched() -> None:
    offered = Offer(team_id="2", giving_ids=["qb2"], receiving_ids=["wr1"])

    assert nfl_provider(_client(week=12)).counter_market("L1", offered) is None


# ── shopping a player ───────────────────────────────────────────────────


def _shopped(client: FakeSleeper, player: str, team: str | None = None) -> TradeMarket:
    market = nfl_provider(client).shop_market("L1", player, team)
    assert market is not None
    return market


def test_a_shopped_player_is_offered_only_in_trades_giving_him_each_as_the_search_prices_it() -> None:
    """Your spare quarterback, for the receivers they hold and you lack."""
    market = _shopped(_client(), "qb2")
    searched = [o for o in _market(_client()).options if o.giving_ids == ("qb2",)]

    assert market.options and all("qb2" in o.giving_ids for o in market.options)
    assert [replace(o, their_margins=()) for o in market.options if o.giving_ids == ("qb2",)] == searched


def test_a_shopped_trade_says_how_it_moves_the_other_sides_lineup_at_each_position() -> None:
    option, *_ = _shopped(_client(), "qb2", "2").options

    assert dict(option.their_margins)["QB"] > 0


def test_shopping_a_player_not_yours_or_with_no_other_roster_is_refused() -> None:
    with pytest.raises(PlayerNotFoundError):
        _shopped(_client(), "wr1")
    for team in ("9", "1"):
        with pytest.raises(TeamNotFoundError):
            _shopped(_client(), "qb2", team)


def test_past_the_deadline_no_player_is_shopped() -> None:
    assert nfl_provider(_client(week=12)).shop_market("L1", "qb2") is None


def _priced(client: FakeSleeper) -> FakeSleeper:
    """Drafts take their receivers in the first round, and your spare quarterback in the tenth."""
    client.adp = {"wr1": {"ppr": 1.0}, "wr2": {"ppr": 2.0}, "wr3": {"ppr": 3.0}, "qb2": {"ppr": 120.0}}
    return client


def test_the_market_carries_how_the_leagues_managers_see_its_players() -> None:
    seen = _market(_priced(_client())).perceived

    assert seen is not None
    assert seen.ranks["wr1"] < seen.ranks["qb2"]
    assert seen.rostered == 11 * 12  # the league's roster spots, every team's


def test_the_leagues_names_are_read_for_the_curves_fit_even_past_the_deadline() -> None:
    """The fit reads every league's completed trades, whether or not it still takes one."""
    ranks = FakeRankLog()
    provider = nfl_provider(_priced(_client(week=12)), ranks=ranks)
    seen = provider.perceived_market("L1")

    assert isinstance(provider, PerceivedMarketProvider)
    assert seen is not None and seen.ranks["wr1"] < seen.ranks["qb2"]
    assert [key for key, _ in ranks.kept] == ["adp:2026:ppr"]  # today's ADP, kept for the trades to come


def test_a_shopped_player_is_never_pitched_for_a_name_they_would_not_give_him_for() -> None:
    """Your tenth-rounder for their first-round receiver gains their lineup nothing they would see."""
    gets = {o.receiving_ids for o in _shopped(_client(), "qb2").options}
    priced = {o.receiving_ids for o in _shopped(_priced(_client()), "qb2").options}

    assert ("wr1",) in gets and ("wr1",) not in priced


# ── the trade window ────────────────────────────────────────────────────


def _window(client: FakeSleeper) -> TradeWindow:
    client.season_schedule = [sched(8, "2026-11-19", "KC", "BAL"), sched(8, "2026-11-22", "DAL", "NYG")]
    return nfl_provider(client).trade_window("L1")


def test_the_window_closes_once_the_deadline_week_is_played_and_dates_it_by_that_weeks_last_game() -> None:
    window = _window(_client(week=9, deadline=8))

    assert (window.open, window.closed_because, window.deadline) == (False, "deadline_passed", date(2026, 11, 22))


def test_the_window_is_open_through_the_deadline_week() -> None:
    window = _window(_client(week=8, deadline=8))

    assert window.open and window.deadline == date(2026, 11, 22)


def test_a_league_with_no_deadline_closes_only_with_its_regular_season() -> None:
    assert _window(_client(week=9, deadline=0)) == TradeWindow(open=True)
    assert _window(_client(week=10, deadline=0)).closed_because == "season_over"
