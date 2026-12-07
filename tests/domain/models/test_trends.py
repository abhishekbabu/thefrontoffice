from thefrontoffice.domain.models.trends import LIFT_CAP, breakout, gated, lift, new_starter, opportunity, rising, trend


def test_a_share_moves_once_it_clears_both_its_step_and_a_sixth_of_the_season() -> None:
    assert opportunity("Min", 31.0, 21.0, step=4.0).way == "up"
    assert opportunity("Min", 15.0, 21.0, step=4.0).way == "down"
    # Past the step, but a tenth of a big season figure is a rotation's noise.
    assert opportunity("Touches", 21.0, 19.0, step=1.0).way == "flat"
    # A sixth more, but under the step that matters for the measure.
    assert opportunity("Snap %", 0.07, 0.05, step=0.10).way == "flat"


def test_a_rise_short_of_a_role_is_no_rise_but_a_fall_counts_wherever_it_lands() -> None:
    assert opportunity("Snap %", 0.24, 0.14, step=0.05, least=0.5).way == "flat"
    assert opportunity("Snap %", 0.30, 0.70, step=0.05, least=0.5).way == "down"


def test_a_share_keeps_its_run_and_whether_it_is_a_percentage() -> None:
    snaps = opportunity("Snap %", 0.7, 0.4, step=0.1, run=[0.4, 0.7], percent=True)

    assert (snaps.run, snaps.percent) == ([0.4, 0.7], True)


def test_a_breakout_is_two_shares_up_none_down_over_two_games() -> None:
    up, flat, down = (opportunity("a", r, 10.0, step=1.0) for r in (14.0, 10.0, 6.0))

    assert breakout([up, up], games=2)
    assert breakout([up, up, flat], games=3)
    assert not breakout([up, flat], games=5)  # one share alone is as often a game script
    assert not breakout([up, up, down], games=5)
    assert not breakout([up, up], games=1)  # one game is a night


def test_lift_is_the_mean_change_against_the_season_capped() -> None:
    minutes, usage = opportunity("Min", 30.0, 20.0, step=1.0), opportunity("Usg", 10.0, 10.0, step=1.0)
    debut = opportunity("Min", 25.0, 0.0, step=1.0)
    tripled = opportunity("Snap %", 0.5, 0.1, step=0.1)

    assert lift([minutes, usage]) == 0.25
    assert lift([debut]) == LIFT_CAP
    assert lift([tripled]) == LIFT_CAP
    assert lift([]) == 0.0


def test_a_trend_reads_its_breakout_and_lift_off_its_measures() -> None:
    measures = [opportunity("Min", 30.0, 20.0, step=1.0), opportunity("Usg", 15.0, 10.0, step=1.0)]

    row = trend(player_id="p", name="P", held="free", games=5, measures=measures)

    assert (row.breakout, row.lift, row.rising) == (True, 0.5, True)


def test_a_role_with_any_share_down_is_not_rising() -> None:
    fewer, sharper = opportunity("Min", 20.0, 30.0, step=1.0), opportunity("xGI/90", 0.9, 0.3, step=0.1)
    steady = opportunity("Min", 30.0, 30.0, step=1.0)

    assert not rising([fewer, sharper])
    assert rising([steady, sharper])
    assert not trend(player_id="p", name="P", held="free", games=4, measures=[fewer, sharper]).rising


def test_playing_time_gates_a_rise_on_any_other_share() -> None:
    fewer = opportunity("Min", 38.0, 51.0, step=15.0)  # down a quarter, though short of its step
    slipped = opportunity("Min", 88.0, 88.4, step=15.0)  # a blowout's worth
    sharper = opportunity("xGI/90", 1.27, 0.38, step=0.1)

    assert fewer.way == "flat"
    assert not gated([fewer, sharper])
    assert not rising([fewer, sharper])
    assert not breakout([fewer, sharper, sharper], games=4)
    assert rising([slipped, sharper])
    assert gated([])


def test_a_new_starter_started_every_recent_game_after_mostly_coming_off_the_bench() -> None:
    assert new_starter([False, False, False, True, True, True], 3)
    assert new_starter([True, False, False, True, True], 2)
    assert not new_starter([True, True, False, True, True], 2)  # he started before
    assert not new_starter([False, True, True], 3)  # too few games before to call it a change
    assert not new_starter([False, False, True, False], 2)  # missed a start
    assert not new_starter([False, False], 0)


def test_a_trend_reads_whether_he_is_a_new_starter_off_his_starts() -> None:
    minutes = [opportunity("Min", 30.0, 20.0, step=1.0)]

    promoted = trend(player_id="p", name="P", held="free", games=2, measures=minutes, starts=[False, False, True, True])

    assert (promoted.new_starter, promoted.start_source) == (True, "reported")
    unread = trend(player_id="p", name="P", held="free", games=2, measures=minutes, start_source="inferred")
    assert (unread.new_starter, unread.start_source) == (False, None)  # no starts were read, from anywhere
