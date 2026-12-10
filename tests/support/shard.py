"""`--shard=i/n`: run only the i-th of n slices of the suite, so CI spreads it over several machines.

A test's slice is a hash of its node id, so every machine and every xdist worker
agrees on it without talking, the slices are about equal, and a new test lands in
one slice without moving the rest. The root conftest loads this as a plugin.
"""

import zlib

import pytest


def parse(spec: str) -> tuple[int, int]:
    """`i/n` as (i, n), 1 <= i <= n."""
    index, _, total = spec.partition("/")
    if not (index.isdigit() and total.isdigit() and 1 <= int(index) <= int(total)):
        raise pytest.UsageError(f"--shard takes i/n with 1 <= i <= n, not {spec!r}")
    return int(index), int(total)


def in_shard(nodeid: str, index: int, total: int) -> bool:
    """Whether a test belongs to slice `index` of `total`."""
    return zlib.crc32(nodeid.encode()) % total == index - 1


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--shard", default="1/1", help="run only slice i of n of the suite (i/n)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    index, total = parse(config.getoption("shard"))
    if total == 1:
        return
    kept = [item for item in items if in_shard(item.nodeid, index, total)]
    config.hook.pytest_deselected(items=[item for item in items if not in_shard(item.nodeid, index, total)])
    items[:] = kept
