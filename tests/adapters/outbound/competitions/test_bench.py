from datetime import date

from thefrontoffice.adapters.outbound.competitions.bench import Placed, armband, period


def test_each_player_the_best_lineup_starts_and_you_did_not_is_counted_over_a_starter_it_leaves_out() -> None:
    players = [
        Placed("s", "Starter", 5.0, started=True),
        Placed("o", "Out", 2.0, started=True),
        Placed("x", "Sat", 6.0, started=False),
        Placed("y", "Sat Too", 9.0, started=False),
        Placed("z", "Rested", 0.0, started=False),
    ]

    # The best starts s, x, y and z, leaving out o: y counts over o, and x over an empty slot.
    found = period(7, players, best={"s", "x", "y", "z"}, day=date(2026, 11, 3))

    assert (found.week, found.scored, found.best) == (7, 7, 20)
    assert [(r.player_id, r.lost, r.day) for r in found.benched] == [
        ("y", 7.0, date(2026, 11, 3)),
        ("x", 6.0, date(2026, 11, 3)),
    ]


def test_a_swap_for_a_starter_scoring_as_much_added_nothing() -> None:
    players = [
        Placed("s", "Starter", 2.0, started=True),
        Placed("o", "Out", 0.0, started=True),
        Placed("x", "Same", 2.0, started=False),
        Placed("y", "Better", 10.0, started=False),
    ]

    found = period(1, players, best={"x", "y"})

    assert [(r.player_id, r.lost) for r in found.benched] == [("y", 10.0)]


def test_the_best_never_reads_below_what_you_scored() -> None:
    players = [Placed("s", "Starter", 10.0, started=True), Placed("x", "Sat", 8.0, started=False)]

    found = period(1, players, best={"x"})

    assert (found.scored, found.best, found.benched) == (10, 10, ())


def test_an_armband_on_a_lesser_scorer_costs_the_difference_and_names_who_should_have_worn_it() -> None:
    worn, top = Placed("c", "Captain", 2.0, started=True), Placed("s", "Star", 12.0, started=True)
    found = period(3, [worn, top], best={"c", "s"})

    counted = armband(found, worn, top, extra=2)

    assert (counted.scored, counted.best) == (18, 38)
    assert [(r.player_id, r.lost, r.armband) for r in counted.benched] == [("s", 20, True)]


def test_the_right_armband_costs_nothing() -> None:
    star = Placed("s", "Star", 12.0, started=True)

    counted = armband(period(3, [star], best={"s"}), star, star, extra=1)

    assert (counted.scored, counted.best, counted.benched) == (24, 24, ())
