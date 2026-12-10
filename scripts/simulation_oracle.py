"""Dump what the Python engines compute for a set of inputs, for the TypeScript port to match.

    uv run python scripts/simulation_oracle.py

Writes `packages/application/src/Simulation.fixture.json`: `math.fsum` and the `statistics` functions over
awkward floats, FPL's auto-sub chances (`rules.substitution_chances`), and whole forecasts
(`forecasting.simulate`, `ranked`, `ranged`) of matchups that reach every path a draw takes — a game under way, a
blank and a double, a doubt, a shared group seeded by its name, made and open moves. Floats are written as
Python's shortest round-trip repr, so a value read back is the double Python held.
"""

import json
import math
import random
import statistics
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from thefrontoffice.adapters.outbound.competitions.premier_league.rules import substitution_chances
from thefrontoffice.application import forecasting
from thefrontoffice.domain.models import Action, LineupMove, MatchupInput, MovePlayer, Outcomes, Stat

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "packages" / "application" / "src" / "Simulation.fixture.json"
SIMULATIONS = 2_000
"""Weeks each matchup is played: enough to reach every branch, few enough to keep the fixture small."""


def numbers() -> list[list[float]]:
    """Lists whose sums and spreads a naive loop gets wrong in the last bits, or that tie a rounding."""
    rng = random.Random(7)
    return [
        [0.1] * 10,
        [1e16, 1.0, -1e16],
        [1.0, 1e100, 1.0, -1e100],
        [0.1, 0.2, 0.3],
        [3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0, 6.0],
        [2.5],
        [1e-300, 2e-300],
        [rng.uniform(-50, 50) for _ in range(40)],
        [round(rng.gauss(5, 3), 2) for _ in range(25)],
        [2.0**53, 1.0, 2.0**-100],
        [2.0**53, -0.5, -(2.0**-54)],
        [5e-324, 1e-310, -3.0],
        [1e17, -1e17, 3e17],
        [0.0, 0.0],
    ]


def stats() -> list[dict[str, Any]]:
    return [
        {
            "values": values,
            "fsum": math.fsum(values),
            "fmean": statistics.fmean(values),
            "median": statistics.median(values),
            "pvariance": statistics.pvariance(values),
            "pstdev": statistics.pstdev(values),
        }
        for values in numbers()
    ]


SUBSTITUTIONS: list[tuple[list[tuple[str, float]], list[tuple[str, float]]]] = [
    (
        [("GKP", 0.1), *[("DEF", 0.2)] * 4, *[("MID", 0.25)] * 4, *[("FWD", 0.3)] * 2],
        [("GKP", 0.0), ("MID", 0.1), ("DEF", 0.5), ("FWD", 0.0)],
    ),
    (
        [("GKP", 1.0), *[("DEF", 1.0)] * 3, *[("MID", 0.0)] * 5, *[("FWD", 0.5)] * 2],
        [("GKP", 0.2), ("FWD", 0.0), ("MID", 1.0), ("DEF", 0.3)],
    ),
    (
        [("GKP", 0.0), *[("DEF", 0.4)] * 5, *[("MID", 0.4)] * 4, ("FWD", 0.9)],
        [("GKP", 1.0), ("DEF", 0.0), ("DEF", 0.0), ("MID", 0.0)],
    ),
]


def substitutions() -> list[dict[str, Any]]:
    return [
        {"starters": starters, "bench": bench, "chances": substitution_chances(starters, bench)}
        for starters, bench in SUBSTITUTIONS
    ]


def player(pid: str, samples: tuple[float, ...], **fields: Any) -> Outcomes:
    return Outcomes(
        player_id=pid, name=f"Player {pid}", projection=sum(samples) / max(len(samples), 1), samples=samples, **fields
    )


def matchups() -> list[MatchupInput]:
    """A points week, a basketball-shaped week of several games, and a football week with groups and moves."""
    football = MatchupInput(
        mine=(
            player("1", (2.0, 6.0, 1.0, 13.0), projection_error=0.1),
            player("1", (2.0, 6.0, 1.0, 13.0), projection_error=0.1),
            player("2", (1.0, 2.0, 9.0), plays=0.75, projection_error=0.1, games=2),
            player("3", (), floor=7.0, remaining=0.0),
            player("4", (3.0, 5.0), floor=2.0, remaining=0.4, group="ARS", shared_error=0.15, projection_error=0.2),
            player("5", (2.0, 2.0, 8.0), games=0),
        ),
        theirs=(
            player("6", (1.0, 15.0, 2.0, 2.0), projection_error=0.1, group="ARS", shared_error=0.1),
            player("7", (4.0, 3.0), plays=0.5, projection_error=0.1),
            player("8", (6.0, 1.0, 2.0, 12.0), games=2, projection_error=0.1),
        ),
        moves=(
            LineupMove(key="a", title="Start Player 9 over Player 2", out=("2",), into=(player("9", (5.0, 6.0, 7.0)),)),
            LineupMove(
                key="b", title="Start Player 10 over Player 5", out=("5",), into=(player("10", (0.0, 20.0), plays=0.6),)
            ),
            LineupMove(
                key="c", title="Start Player 2 over Player 11", out=("2",), into=(player("11", (4.0, 4.0)),), made=True
            ),
            LineupMove(
                key="d", title="Start Player 9 over Player 99", out=("99",), into=(player("9", (5.0, 6.0, 7.0)),)
            ),
            LineupMove(key="e", title="Start Player 15", out=(), into=(player("15", ()),)),
            LineupMove(key="f", title="Bench Player 3", out=("3",), into=()),
            LineupMove(key="g", title="Start Player 9 over Player 1", out=("1",), into=(player("9", (5.0, 6.0, 7.0)),)),
        ),
        seed=210_987_654_321,
        ranged=(
            player("12", (3.0, 9.0, 1.0)),
            player("13", (2.0,), games=3),
            player("14", ()),
            player("16", (4.0, 1.0), group="CHE", shared_error=0.1, projection_error=0.2),
        ),
    )
    bare = MatchupInput(mine=(player("1", (1.0, 2.0)),), theirs=(player("2", (1.0, 2.0)),), seed=0)
    empty = MatchupInput(mine=(), theirs=(), seed=5)
    return [football, bare, empty]


def actions() -> list[Action]:
    """A to-do list for the football matchup: a move it prices, one it prices at a loss, a keeper's add, one it
    cannot price."""
    return [
        Action(
            kind="lineup",
            urgency="soon",
            title="Start Player 9 over Player 2",
            reason="Form.",
            player_id="9",
            replaces="2",
        ),
        Action(
            kind="lineup",
            urgency="now",
            title="Start Player 10 over Player 5",
            reason="Ceiling.",
            player_id="10",
            replaces="5",
        ),
        Action(
            kind="waiver",
            urgency="soon",
            key="add-11",
            title="Add Player 11 for Player 2",
            reason="A keeper. Starts over him.",
            player_id="11",
            replaces="2",
            pickup="keeper",
            evidence=[Stat(label="Form", value='Ødegaard 9.1 \u2014 "hot"')],
            players=[
                MovePlayer(side="in", player_id="11", name="Zoë", position="MID", team="ARS", held="free agent"),
                MovePlayer(
                    side="out",
                    player_id="2",
                    name="Player 2",
                    position="",
                    team="",
                    held="starter",
                    figures=[Stat(label="xP", value="5.2")],
                ),
            ],
        ),
        Action(
            kind="lineup",
            urgency="soon",
            title="Start Player 2 over Player 11",
            reason="Made.",
            player_id="2",
            replaces="11",
        ),
        Action(kind="chip", urgency="later", title="Play the Wildcard", reason="Doubles ahead."),
    ]


def encode(value: Any) -> Any:
    """Tuples as lists, dataclasses as dicts, models as their JSON: what the TypeScript reads back."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "__dataclass_fields__"):
        return encode(asdict(value))
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    return value


def forecasts() -> list[dict[str, Any]]:
    found = []
    for matchup in matchups():
        forecast = forecasting.simulate(matchup, SIMULATIONS)
        found.append(
            {
                "matchup": encode(matchup),
                "simulations": SIMULATIONS,
                "forecast": encode(forecast),
                "ranged": encode(forecasting.ranged(matchup, SIMULATIONS)),
                "actions": encode(actions()),
                "ranked": encode(forecasting.ranked(actions(), forecast, matchup)),
                "pickups": encode(forecasting.pickup_chances(forecast, matchup)),
            }
        )
    return found


def oracle() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "stats": stats(),
        "substitutions": substitutions(),
        "forecasts": forecasts(),
    }


def main(path: Path = FIXTURE) -> int:
    path.write_text(json.dumps(oracle(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
