"""Tests for keeping each league's build on disk: `storage/builds.py`."""

from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.builds import DiskBuildStore
from thefrontoffice.domain.models import Build

SCOPE = "build:nba-yahoo:466.l.1"


def test_a_build_survives_the_round_trip_through_the_file(tmp_path: Path) -> None:
    DiskBuildStore(DiskCache(tmp_path)).save(SCOPE, Build(punted=["FG%", "AST"]))

    # A fresh store on the same directory: what a restarted server reads.
    assert DiskBuildStore(DiskCache(tmp_path)).build(SCOPE) == Build(punted=["FG%", "AST"])


def test_no_build_kept_is_none(tmp_path: Path) -> None:
    assert DiskBuildStore(DiskCache(tmp_path)).build(SCOPE) is None


def test_a_build_kept_in_another_shape_reads_as_none(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(SCOPE, {"punted": 3})

    assert DiskBuildStore(cache).build(SCOPE) is None
