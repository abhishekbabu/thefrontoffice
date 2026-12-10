import pytest

from support.shard import in_shard, parse

IDS = [f"tests/test_m{m}.py::test_{t}[{p}]" for m in range(20) for t in range(10) for p in ("a", "b")]


def test_every_test_lands_in_exactly_one_slice() -> None:
    for nodeid in IDS:
        assert sum(in_shard(nodeid, i, 3) for i in (1, 2, 3)) == 1


def test_the_slices_are_about_equal() -> None:
    sizes = [sum(in_shard(nodeid, i, 3) for nodeid in IDS) for i in (1, 2, 3)]
    assert min(sizes) > len(IDS) / 3 * 0.8


def test_one_slice_is_the_whole_suite() -> None:
    assert all(in_shard(nodeid, 1, 1) for nodeid in IDS)


def test_a_spec_reads_as_index_and_total() -> None:
    assert parse("2/3") == (2, 3)


@pytest.mark.parametrize("spec", ["0/2", "3/2", "2", "a/b", "1/0"])
def test_a_slice_outside_the_suite_is_refused(spec: str) -> None:
    with pytest.raises(pytest.UsageError):
        parse(spec)
