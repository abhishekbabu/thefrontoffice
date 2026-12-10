import json
import math
from pathlib import Path

import simulation_oracle as oracle

from thefrontoffice.application import forecasting


def test_stats_are_python_s_own_over_each_list() -> None:
    rows = oracle.stats()

    assert len(rows) == len(oracle.numbers())
    assert rows[1]["fsum"] == math.fsum([1e16, 1.0, -1e16]) == 1.0


def test_each_forecast_is_the_engine_s_for_its_matchup() -> None:
    recorded = oracle.forecasts()
    football = oracle.matchups()[0]

    assert recorded[0]["forecast"]["win"] == forecasting.simulate(football, oracle.SIMULATIONS).win
    assert set(recorded[0]["forecast"]["moves"]) == {move.key for move in football.moves}
    assert recorded[2]["forecast"]["win"] == 0.5


def test_a_matchup_is_written_as_plain_json() -> None:
    encoded = oracle.encode(oracle.matchups()[0])

    assert encoded["moves"][2]["made"] is True
    assert isinstance(encoded["mine"][0]["samples"], list)


def test_main_writes_every_part_to_the_fixture(tmp_path: Path) -> None:
    path = tmp_path / "fixture.json"

    assert oracle.main(path) == 0
    written = json.loads(path.read_text(encoding="utf-8"))
    assert len(written["substitutions"]) == len(oracle.SUBSTITUTIONS)
    assert len(written["forecasts"]) == len(oracle.matchups())
