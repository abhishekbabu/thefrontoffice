import json
import random
from pathlib import Path

import py_random_streams as streams


def test_each_stream_is_what_a_fresh_generator_draws() -> None:
    recorded = streams.streams(42)
    rng = random.Random(42)

    assert recorded["seed"] == {"int": "42"}
    assert recorded["random"][:3] == [rng.random() for _ in range(3)]
    assert recorded["shuffle"] != list(range(20))


def test_a_str_seed_is_recorded_as_one_and_draws_its_own_stream() -> None:
    recorded = streams.streams("9:ranges")

    assert recorded["seed"] == {"str": "9:ranges"}
    assert recorded["random"][0] == random.Random("9:ranges").random()
    assert recorded["random"] != streams.streams(9)["random"]


def test_ints_too_wide_for_a_json_number_are_written_as_strings() -> None:
    recorded = streams.streams(2**80 + 3)

    assert recorded["seed"] == {"int": str(2**80 + 3)}
    assert all(isinstance(bits, str) for _, bits in recorded["getrandbits"])


def test_main_writes_every_seed_to_the_fixture(tmp_path: Path) -> None:
    path = tmp_path / "fixture.json"

    assert streams.main(path) == 0
    written = json.loads(path.read_text(encoding="utf-8"))
    assert len(written["seeds"]) == len(streams.INT_SEEDS) + len(streams.STR_SEEDS)
