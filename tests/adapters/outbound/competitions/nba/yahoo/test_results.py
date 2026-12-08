"""Tests for the season played as Yahoo holds it: `nba/yahoo/results.py`, through the provider's port."""

from datetime import date

from support.nba import FakeNBA, FakeYahoo, make_player, nba_provider, yahoo_league, yahoo_team

from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.types import Average, MatchupSide, Pairing, YahooLine
from thefrontoffice.domain.errors import PlatformError

MON, TUE = date(2026, 11, 2), date(2026, 11, 3)
TODAY = date(2026, 12, 7)
TEAMS = [
    yahoo_team("My Team", "t.1", rank=2, wins=0, losses=1, mine=True),
    yahoo_team("Two", "t.2", rank=1, wins=1, losses=0),
    yahoo_team("Three", "t.3", rank=3, wins=1, losses=0),
    yahoo_team("Four", "t.4", rank=4, wins=0, losses=1),
]


def side(key: str, pts: str = "", points: str = "") -> MatchupSide:
    return MatchupSide(team_key=key, name=key, points=points, stats={"12": pts, "19": "40"} if pts else {})


def pairing(a: MatchupSide, b: MatchupSide, status: str = "postevent", playoffs: bool = False) -> Pairing:
    return Pairing(start=MON, end=TUE, mine=a, opponent=b, status=status, playoffs=playoffs)


def yahoo(**matchups: list[Pairing]) -> FakeYahoo:
    found = FakeYahoo(teams=TEAMS)
    found.league_matchups = {int(week.removeprefix("w")): pairings for week, pairings in matchups.items()}
    found.slots = {"PG": 1, "C": 1, "BN": 1, "IL": 1}
    return found


def test_every_settled_week_scores_each_side_in_the_leagues_categories() -> None:
    week_one = [pairing(side("t.1", "400"), side("t.2", "500")), pairing(side("t.3", "450"), side("t.4", "-"))]
    under_way = [pairing(side("t.1", "1"), side("t.2", "2"), status="midevent")]
    fake = yahoo(w1=week_one, w2=under_way)

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("466.l.1")

    assert found.mine == "t.1" and found.names["t.3"] == "Three"
    assert [w.week for w in found.weeks] == [1]
    scores = {s.team_id: s for s in found.weeks[0].scores}
    assert scores["t.1"].opponent == "t.2" and scores["t.2"].opponent == "t.1"
    assert scores["t.1"].categories["PTS"] == 400
    assert "PTS" not in scores["t.4"].categories  # a dash is no figure
    assert next(c for c in found.categories if c.name == "TO").fewer_wins
    assert found.unit == "starts"


def test_a_points_league_scores_each_side_in_its_points_and_counts_lineups_in_points() -> None:
    fake = yahoo(w1=[pairing(side("t.1", points="101.5"), side("t.2", points="99"))])
    fake.day_lines = {
        MON: {
            "t.1": [
                make_player("Starter", position="PG", selected_position="PG", stats={"12": "10"}, points="10"),
                make_player("Benched", position="C", selected_position="BN", stats={"12": "20"}, points="25"),
            ]
        }
    }

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league(scoring_type="headpoint")).season_results(
        ""
    )

    assert [s.points for s in found.weeks[0].scores] == [101.5, 99]
    assert found.categories == () and found.unit == "pts"
    assert found.lineups is not None
    monday = next(p for p in found.lineups if p.benched)
    assert (monday.scored, monday.best) == (10, 35)
    assert monday.benched[0].player == "Benched"
    assert fake.days_read == [MON, TUE]


def test_playoff_weeks_are_left_out() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "1"), side("t.2", "2"), playoffs=True)])

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    assert found.weeks == ()


def test_a_league_setting_lineups_for_the_week_has_no_lineups_to_judge() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "1"), side("t.2", "2"))])
    fake.weekly_lineups = True

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    assert found.lineups is None and fake.days_read == []


def test_a_day_that_would_not_load_leaves_the_lineups_out_rather_than_part_counted() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "1"), side("t.2", "2"))])
    fake.today_error = PlatformError("not carried")

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    assert found.lineups is None and [w.week for w in found.weeks] == [1]


def test_days_from_today_on_are_not_judged() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "1"), side("t.2", "2"))])

    nba_provider(fake, nba=FakeNBA(today=TUE), league=yahoo_league()).season_results("")

    assert fake.days_read == [MON]


def test_a_category_week_is_rescored_with_the_best_lineups_on_each_day() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "400"), side("t.2", "500"))])
    fake.day_lines = {
        MON: {
            "t.1": [
                make_player("Starter", position="PG", selected_position="PG", stats={"12": "10"}),
                make_player("Benched", position="C", selected_position="BN", stats={"12": "20"}),
            ]
        }
    }

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    (week,) = found.weeks
    assert week.best is not None
    assert (week.best.team_id, week.best.opponent, week.best.categories["PTS"]) == ("t.1", "t.2", 420)


def test_a_week_you_played_nobody_in_is_not_rescored() -> None:
    fake = yahoo(w1=[pairing(side("t.3", "1"), side("t.4", "2"))])

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    assert found.weeks[0].best is None


SAT_OUT = {"12": "0", "15": "0"}
LAKERS_MONDAY = [ScheduledGame(week=0, date=MON.isoformat(), home="LAL", away="BOS")]


def hurt_week(fake: FakeYahoo, points: str = "") -> None:
    """Monday: a centre who scored 5 started while Jackson, a centre averaging 16, sat in the injured slot."""
    fake.day_lines = {
        MON: {
            "t.1": [
                make_player("Gobert", key="g", position="C", selected_position="C", stats={"12": "5"}, points="5"),
                make_player("Jackson", key="j", position="C", selected_position="IL", stats=SAT_OUT),
            ]
        }
    }
    fake.lines = {Average.SEASON: {"j": YahooLine(stats={"12": "16"}, points=points)}}


def test_a_category_week_is_rescored_had_whoever_was_out_hurt_played_his_usual_game() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "400"), side("t.2", "500"))])
    hurt_week(fake)

    found = nba_provider(fake, nba=FakeNBA(today=TODAY, slate=LAKERS_MONDAY), league=yahoo_league()).season_results("")

    (week,) = found.weeks
    assert week.healthy is not None and week.healthy.categories["PTS"] == 411
    assert found.missed is not None
    assert [(m.week, m.player, m.missed, m.started) for m in found.missed] == [(1, "Jackson", 1, 1)]


def test_a_points_week_adds_what_he_would_have_scored_over_who_started() -> None:
    fake = yahoo(w1=[pairing(side("t.1", points="101.5"), side("t.2", points="99"))])
    hurt_week(fake, points="16")
    league = yahoo_league(scoring_type="headpoint")

    found = nba_provider(fake, nba=FakeNBA(today=TODAY, slate=LAKERS_MONDAY), league=league).season_results("")

    (week,) = found.weeks
    assert week.healthy is not None and week.healthy.points == 112.5
    assert found.missed is not None and found.missed[0].lost == 11


def test_a_week_nobody_was_out_reads_as_it_stands_without_asking_for_averages() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "400"), side("t.2", "500"))])
    hurt_week(fake)

    found = nba_provider(fake, nba=FakeNBA(today=TODAY), league=yahoo_league()).season_results("")

    (week,) = found.weeks
    assert week.healthy is not None and week.healthy.categories == {"PTS": 400, "TO": 40}
    assert found.missed == () and fake.averaged == []


def test_averages_that_would_not_load_leave_injuries_unread() -> None:
    fake = yahoo(w1=[pairing(side("t.1", "400"), side("t.2", "500"))])
    hurt_week(fake)
    fake.averages_error = PlatformError("not carried")

    found = nba_provider(fake, nba=FakeNBA(today=TODAY, slate=LAKERS_MONDAY), league=yahoo_league()).season_results("")

    assert found.missed is None and found.weeks[0].healthy is None
    assert found.lineups is not None
