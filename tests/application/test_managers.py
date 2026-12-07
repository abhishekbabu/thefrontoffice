"""Manager profiles and the blind-bid guide, counted from fixture move logs: a weekly points league with bids, and a
daily categories league whose players list several positions."""

from datetime import UTC, datetime, timedelta

import pytest

from thefrontoffice.application import managers
from thefrontoffice.domain.models import ActivityMove, ActivityRow, MoveLog, TeamRef

START = datetime(2026, 9, 8, tzinfo=UTC)


def add(team: str, player: str, position: str, *, day: int = 0, bid: int | None = None, drop: str = "") -> ActivityRow:
    """One team's add off the wire, `day` days into the season, won with `bid` where a blind bid decided it."""
    moves = [ActivityMove(player_id=player, player=player, position=position, change="added", manager=team)]
    if drop:
        moves.append(ActivityMove(player_id=drop, player=drop, change="dropped", manager=team))
    return ActivityRow(
        who=team, what="Add" if bid is None else "Waiver", moves=moves, bid_value=bid, at=START + timedelta(days=day)
    )


def teams(*names: str) -> list[TeamRef]:
    """Teams by name, each its id the name lowercased."""
    return [TeamRef(team_id=f"t.{name.lower()}", name=name) for name in names]


def trade(*sides: tuple[str, str], day: int = 0) -> ActivityRow:
    """A trade: each `(team, player)` the player that team got."""
    return ActivityRow(
        who=" ↔ ".join(team for team, _ in sides),
        what="Trade",
        moves=[ActivityMove(player_id=p, player=p, change="added", manager=team) for team, p in sides],
        at=START + timedelta(days=day),
    )


POINTS_LEAGUE = MoveLog(
    weeks=10,
    teams=[*teams("Giddey", "Flaggots"), TeamRef(team_id="t.lizzo", name="Lizzo", is_mine=True), *teams("Quiet")],
    moves=[
        trade(("Giddey", "a"), ("Flaggots", "b")),
        trade(("Giddey", "c"), ("Lizzo", "d"), day=14),
        trade(("Giddey", "e"), ("Quiet", "f"), day=30),
        *(add("Flaggots", f"fl{i}", "WR", day=7 * i, bid=b) for i, b in enumerate([3, 5, 7, 9, 31])),
        *(add("Lizzo", f"lz{i}", "RB", day=4 * i, bid=b) for i, b in enumerate([1, 2, 4])),
        add("Giddey", "g1", "WR", day=40, bid=12),
    ],
)


def test_a_trade_counts_once_for_each_side_and_names_its_partners() -> None:
    by_team = {p.team: p for p in managers.profile(POINTS_LEAGUE).profiles}

    assert (by_team["Giddey"].trades, by_team["Flaggots"].trades, by_team["Quiet"].trades) == (3, 1, 1)
    assert [(p.team, p.trades) for p in by_team["Giddey"].partners] == [("Flaggots", 1), ("Lizzo", 1), ("Quiet", 1)]
    assert [p.team for p in by_team["Quiet"].partners] == ["Giddey"]


def test_a_trades_players_are_not_adds() -> None:
    by_team = {p.team: p for p in managers.profile(POINTS_LEAGUE).profiles}

    assert (by_team["Giddey"].adds, by_team["Flaggots"].adds, by_team["Lizzo"].adds) == (1, 5, 3)
    assert by_team["Flaggots"].adds_per_week == 0.5


def test_a_team_with_no_moves_still_has_a_profile_and_holds() -> None:
    log = POINTS_LEAGUE.model_copy(update={"teams": [*POINTS_LEAGUE.teams, *teams("Absent")]})

    absent = next(p for p in managers.profile(log).profiles if p.team == "Absent")

    assert (absent.trades, absent.adds, absent.days_between_adds, absent.style) == (0, 0, None, "holder")


def test_styles_are_read_against_the_leagues_own_spread() -> None:
    """Top quarter by trades, and at least two, deals; above the median's adds a week (0.1) streams; the rest hold."""
    result = managers.profile(POINTS_LEAGUE)
    styles = {p.team: p.style for p in result.profiles}

    assert (result.dealer_trades, result.streamer_adds) == (2, 0.1)
    assert styles == {"Giddey": "dealer", "Flaggots": "streamer", "Lizzo": "streamer", "Quiet": "holder"}


def test_nobody_deals_on_a_single_trade() -> None:
    log = MoveLog(weeks=4, teams=teams("A", "B", "C"), moves=[trade(("A", "x"), ("B", "y"))])

    result = managers.profile(log)

    assert result.dealer_trades == managers.MIN_DEALER_TRADES
    assert {p.style for p in result.profiles} == {"holder"}


def test_the_time_between_adds_is_the_mean_gap_one_move_adding_several_counting_once() -> None:
    row = add("A", "p1", "C", day=0)
    double = row.model_copy(update={"moves": [*row.moves, row.moves[0].model_copy(update={"player_id": "p2"})]})
    log = MoveLog(weeks=3, teams=teams("A"), moves=[double, add("A", "p3", "C", day=6), add("A", "p4", "C", day=10)])

    (profile,) = managers.profile(log).profiles

    assert (profile.adds, profile.days_between_adds) == (4, 5.0)


def test_yours_is_marked_and_the_busiest_dealers_come_first() -> None:
    profiles = managers.profile(POINTS_LEAGUE).profiles

    assert [p.team for p in profiles if p.is_mine] == ["Lizzo"]
    assert profiles[0].team == "Giddey"


def test_bids_are_summarised_by_position_with_a_suggestion_above_most_of_them() -> None:
    """Five WR bids (3, 5, 7, 9, 31) and Giddey's 12: 70% of six is the fifth, 12, so 13 beats five of six."""
    guide = {g.position: g for g in managers.profile(POINTS_LEAGUE).bids}

    wr = guide["WR"]
    assert (wr.bids, wr.median, wr.top, wr.suggested, wr.beats, wr.pooled) == (6, 8.0, 31, 13, 0.83, False)


def test_a_position_with_few_bids_borrows_every_positions_for_its_suggestion() -> None:
    rb = next(g for g in managers.profile(POINTS_LEAGUE).bids if g.position == "RB")

    assert (rb.bids, rb.median, rb.top, rb.pooled) == (3, 2.0, 4, True)
    assert rb.suggested == managers.suggest([3, 5, 7, 9, 31, 1, 2, 4, 12])[0]


def test_a_claim_won_for_nothing_is_a_winning_bid_too() -> None:
    log = MoveLog(weeks=1, teams=teams("A"), moves=[add("A", "p", "TE", bid=0), add("A", "q", "TE", bid=4)])

    [te] = managers.profile(log).bids

    assert (te.bids, te.median, te.top) == (2, 2.0, 4)


def test_a_league_without_blind_bids_has_no_guide() -> None:
    log = MoveLog(weeks=2, teams=teams("A"), moves=[add("A", "p", "PG")])

    assert managers.profile(log).bids == []


def test_a_categories_leagues_players_group_under_their_first_listed_position() -> None:
    log = MoveLog(
        weeks=5,
        teams=teams("A", "B"),
        moves=[add("A", f"p{i}", "PG,SG", day=i, bid=b) for i, b in enumerate([2, 4, 6, 8, 10])]
        + [add("B", "c", "C", bid=20), trade(("A", "x"), ("B", "y"))],
    )

    guide = {g.position: g for g in managers.profile(log).bids}

    assert set(guide) == {"PG", "C"}
    assert (guide["PG"].bids, guide["PG"].suggested, guide["PG"].pooled) == (5, 9, False)


@pytest.mark.parametrize(
    ("bids", "expected"),
    [([5], (6, 1.0)), ([1, 1, 1, 1], (2, 1.0)), ([0, 10, 20, 30, 40, 50, 60, 70, 80, 90], (61, 0.7))],
)
def test_a_suggestion_is_the_least_whole_bid_above_its_share(bids: list[int], expected: tuple[int, float]) -> None:
    assert managers.suggest(bids) == expected


@pytest.mark.parametrize(("position", "primary"), [("WR", "WR"), ("PG,SG", "PG"), ("SF/PF", "SF"), ("", "")])
def test_a_players_primary_position_is_the_first_he_lists(position: str, primary: str) -> None:
    assert managers.primary(position) == primary


def test_each_profile_carries_its_teams_id_from_the_table_or_else_from_its_moves() -> None:
    row = add("Unlisted", "p", "C")
    keyed = row.model_copy(update={"moves": [m.model_copy(update={"team_id": "t.9"}) for m in row.moves]})
    log = MoveLog(weeks=1, teams=teams("A"), moves=[keyed])

    ids = {p.team: p.team_id for p in managers.profile(log).profiles}

    assert ids == {"A": "t.a", "Unlisted": "t.9"}
