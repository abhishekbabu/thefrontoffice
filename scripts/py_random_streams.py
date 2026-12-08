"""Dump what CPython's `random.Random` draws for a set of seeds, for the TypeScript `PyRandom` to match exactly.

    uv run python scripts/py_random_streams.py

Writes `packages/application/src/PyRandom.fixture.json`. Each method starts from a fresh
`Random(seed)`, except `interleaved`, which mixes them on one generator so `gauss`'s kept
second draw is seen to survive the calls between. Ints are written as strings, since some
exceed what a JSON number holds exactly; floats as Python's shortest round-trip repr.
"""

import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "packages" / "application" / "src" / "PyRandom.fixture.json"

INT_SEEDS = (0, 1, 42, -7, 2**32 + 5, 2**80 + 3, 12345678901234567890)
STR_SEEDS = ("", "a", "2026:points", "9:ranges", "héllo ⚽")
DRAWS = 256
BITS = (1, 5, 31, 32, 33, 64, 100)
BELOW = (1, 2, 3, 10, 1000, 2**31 + 11, 2**40 + 3)
POPULATION = ("a", "b", "c", "d", "e", "f", "g")
WEIGHTS = (0.5, 2.0, 1.25, 0.0, 3.0, 0.1, 1.0)


def streams(seed: int | str) -> dict[str, Any]:
    """What each method draws from a fresh generator seeded `seed`."""

    def fresh() -> random.Random:
        return random.Random(seed)

    rng = fresh()
    interleaved: list[float | int | str] = [
        rng.gauss(),
        rng.random(),
        rng.gauss(),
        rng.choice(range(7)),
        rng.gauss(2.0, 3.0),
        rng.gauss(2.0, 3.0),
        str(rng.getrandbits(40)),
        rng.gauss(),
    ]
    shuffled = list(range(20))
    fresh_shuffle = fresh()
    fresh_shuffle.shuffle(shuffled)
    cumulative = [sum(WEIGHTS[: i + 1]) for i in range(len(WEIGHTS))]
    return {
        "seed": {"str": seed} if isinstance(seed, str) else {"int": str(seed)},
        "random": [r.random() for r in [fresh()] for _ in range(DRAWS)],
        "gauss": [r.gauss(1.0, 0.25) for r in [fresh()] for _ in range(51)],
        "getrandbits": [[k, str(r.getrandbits(k))] for r in [fresh()] for k in BITS],
        "choice": [[str(n), [str(r.choice(range(n))) for _ in range(20)]] for r in [fresh()] for n in BELOW],
        "choices": {
            "plain": fresh().choices(POPULATION, k=50),
            "weighted": fresh().choices(POPULATION, weights=WEIGHTS, k=50),
            "cumulative": fresh().choices(POPULATION, cum_weights=cumulative, k=50),
        },
        "shuffle": shuffled,
        "interleaved": interleaved,
    }


def fixture() -> dict[str, Any]:
    """Every seed's streams, with the interpreter that drew them."""
    return {
        "python": sys.version.split()[0],
        "population": list(POPULATION),
        "weights": list(WEIGHTS),
        "seeds": [streams(seed) for seed in (*INT_SEEDS, *STR_SEEDS)],
    }


def main(path: Path = FIXTURE) -> int:
    path.write_text(json.dumps(fixture(), ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
