"""Tests for football's usage trends: `nfl/trends.py`.

The club is LV, 100 offensive snaps a week. Bowers, its tight end, plays weeks 1-3 and is out
since; Mayer, his backup, takes his snaps from week 4. Every figure can be checked with a pencil.
"""

from dataclasses import replace

import pytest
from support.nfl import SLEEPER_USER_ID, game_line, proj, week_of

from thefrontoffice.adapters.outbound.competitions.nfl.trends import board
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    NFLGameLine,
    PlayerMeta,
    SleeperLeague,
    SleeperRoster,
)

LEAGUE = SleeperLeague(
    league_id="L1", name="Small", season="2026", total_rosters=2, scoring_format="pts_ppr", roster_positions=["BN"]
)
PLAYERS = {
    "te1": PlayerMeta(player_id="te1", name="Brock Bowers", position="TE", team="LV", injury_status="Out"),
    "te2": PlayerMeta(player_id="te2", name="Michael Mayer", position="TE", team="LV"),
    "wr1": PlayerMeta(player_id="wr1", name="Steady Receiver", position="WR", team="LV"),
    "rb1": PlayerMeta(player_id="rb1", name="Rival Back", position="RB", team="LV"),
}


def _line(
    pid: str, week: int, position: str, snaps: float, targets: float, points: float = 8.0, **stats: float
) -> NFLGameLine:
    counted = {"off_snp": snaps, "tm_off_snp": 100.0, "rec_tgt": targets, "pts_ppr": points, **stats}
    return NFLGameLine(player_id=pid, week=week, team="LV", opponent="KC", position=position, stats=counted)


def _season() -> list[NFLGameLine]:
    return [
        *(_line("te1", w, "TE", 80.0, 8.0) for w in (1, 2, 3)),
        *(
            _line(
                "te2",
                w,
                "TE",
                80.0 if w > 3 else 20.0,
                7.0 if w > 3 else 1.0,
                rec=5 if w > 3 else 1,
                points=14.0 if w > 3 else 3.0,
            )
            for w in range(1, 7)
        ),
        *(_line("wr1", w, "WR", 90.0, 10.0, rec=6) for w in range(1, 7)),
        *(_line("rb1", w, "RB", 60.0, 3.0, rush_att=15, rec=2) for w in range(1, 7)),
    ]


def _week() -> Week:
    mine = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["wr1"], starter_ids=[])
    rival = SleeperRoster(roster_id=2, owner_id="them", player_ids=["rb1"], starter_ids=[])
    state = week_of(LEAGUE, mine, [proj("wr1", "Steady Receiver", "WR", 8.0, team="LV")], PLAYERS, lines=_season())
    return replace(state, rosters=[mine, rival])


def test_the_backup_who_took_the_starters_snaps_is_the_wires_breakout_and_says_whose() -> None:
    trends = board(_week()).trends

    assert [(t.name, t.held) for t in trends] == [("Michael Mayer", "free"), ("Steady Receiver", "mine")]
    assert board(_week()).watchable
    mayer = trends[0]
    snaps, targets, touches = mayer.measures
    assert (snaps.label, snaps.percent, snaps.way) == ("Snap %", True, "up")
    assert (snaps.recent, snaps.season) == pytest.approx((0.8, 0.5))
    assert (targets.recent, targets.way) == (pytest.approx(7 / 20), "up")
    assert (touches.recent, touches.season, touches.way) == (5.0, 3.0, "flat")
    assert mayer.breakout and mayer.reason is not None
    assert [m.name for m in mayer.reason.teammates] == ["Brock Bowers"]


def test_a_rivals_steady_role_is_left_off_and_yours_is_kept() -> None:
    names = {t.name for t in board(_week()).trends}

    assert "Rival Back" not in names
    assert "Steady Receiver" in names


def test_a_back_counts_carries_and_catches_as_touches() -> None:
    rival = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["rb1"], starter_ids=[])
    state = week_of(LEAGUE, rival, [], PLAYERS, lines=_season())

    [back] = [t for t in board(state).trends if t.name == "Rival Back"]

    assert back.measures[-1].recent == 17.0


def test_a_player_with_one_game_or_at_a_position_without_snaps_is_not_read() -> None:
    lines = [_line("te2", 1, "TE", 80.0, 7.0), game_line("k1", 1, position="K", team="LV", gp=1, pts_ppr=9.0)]
    players = {**PLAYERS, "k1": PlayerMeta(player_id="k1", name="Kicker", position="K", team="LV")}
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["te2", "k1"], starter_ids=[])

    assert board(week_of(LEAGUE, roster, [], players, lines=lines)).trends == []


def test_a_backup_on_the_field_for_most_snaps_since_his_starter_went_out_is_a_new_starter() -> None:
    [mayer] = [t for t in board(_week()).trends if t.name == "Michael Mayer"]
    [steady] = [t for t in board(_week()).trends if t.name == "Steady Receiver"]

    assert mayer.new_starter
    assert not steady.new_starter
