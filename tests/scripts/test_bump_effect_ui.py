"""Tests for the Effect UI pin bump: which commit it picks, what it writes, and what it refuses."""

from pathlib import Path

import bump_effect_ui
import pytest
from bump_effect_ui import BumpError, Commit, Web, bump, newest_published, notes, pinned, repinned

OLD = "b8c1614"

PACKAGE_JSON = """{
  "dependencies": {
    "@effect/ui": "https://pkg.pr.new/Effect-TS/ui/@effect/ui@b8c1614",
    "@effect/ui-kit": "https://pkg.pr.new/Effect-TS/ui/@effect/ui-kit@b8c1614",
    "effect": "^4.1.6"
  }
}
"""


def _commit(sha: str, subject: str) -> dict[str, object]:
    return {"sha": sha + "0" * 33, "commit": {"message": f"{subject}\n\nbody"}}


def _web(main: list[tuple[str, str]], published: set[str]) -> tuple[Web, list[str]]:
    """GitHub answering with `main`'s commits, newest first, and pkg.pr.new holding the `published` SHAs."""
    asked: list[str] = []

    def get_json(url: str) -> object:
        asked.append(url)
        if "/compare/" in url:
            # GitHub lists a comparison oldest first.
            return {"commits": [_commit(sha, subject) for sha, subject in reversed(main)]}
        return [_commit(sha, subject) for sha, subject in main]

    def exists(url: str) -> bool:
        asked.append(url)
        return url.rsplit("@", 1)[1] in published

    return Web(get_json=get_json, exists=exists), asked


@pytest.fixture
def package_json(tmp_path: Path) -> Path:
    path = tmp_path / "package.json"
    path.write_text(PACKAGE_JSON, encoding="utf-8")
    return path


def test_the_pin_is_read_from_both_packages() -> None:
    assert pinned(PACKAGE_JSON) == OLD


def test_a_pin_the_packages_disagree_on_is_refused() -> None:
    with pytest.raises(BumpError, match="different commits"):
        pinned(PACKAGE_JSON.replace("ui-kit@b8c1614", "ui-kit@1234567"))


def test_a_package_not_pinned_to_pkg_pr_new_is_refused() -> None:
    with pytest.raises(BumpError, match="does not pin both"):
        pinned(PACKAGE_JSON.replace("https://pkg.pr.new/Effect-TS/ui/@effect/ui-kit@b8c1614", "^0.1.0"))


def test_repinning_rewrites_both_urls_and_nothing_else() -> None:
    text = repinned(PACKAGE_JSON, "9a74c82")

    assert pinned(text) == "9a74c82"
    assert '"effect": "^4.1.6"' in text


def test_the_newest_commit_with_a_snapshot_of_both_packages_is_taken() -> None:
    # pkg.pr.new skipped the newest commit, as it does now and then.
    web, _ = _web([("17e88f6", "Skipped"), ("9a74c82", "Published"), ("870ef58", "Older")], {"9a74c82", "870ef58"})

    assert newest_published(web) == "9a74c82"


def test_no_published_commit_is_an_error_not_a_guess() -> None:
    web, _ = _web([("17e88f6", "Skipped")], set())

    with pytest.raises(BumpError, match="has a pkg.pr.new snapshot"):
        newest_published(web)


def test_a_bump_writes_the_new_pin_relocks_and_lists_the_commits_since(package_json: Path) -> None:
    web, _ = _web([("9a74c82", "Show a not-allowed cursor"), ("b0c604f", "Make modal dialogs aria-modal")], {"9a74c82"})
    locked: list[bool] = []

    old, new, commits = bump(web, None, package_json=package_json, lock=lambda: locked.append(True))

    assert (old, new) == (OLD, "9a74c82")
    assert pinned(package_json.read_text(encoding="utf-8")) == "9a74c82"
    assert locked == [True]
    assert commits == [
        Commit("9a74c82", "Show a not-allowed cursor"),
        Commit("b0c604f", "Make modal dialogs aria-modal"),
    ]


def test_a_named_commit_without_a_snapshot_changes_nothing(package_json: Path) -> None:
    web, _ = _web([], set())

    with pytest.raises(BumpError, match="no snapshot"):
        bump(web, "1234567", package_json=package_json, lock=lambda: None)

    assert package_json.read_text(encoding="utf-8") == PACKAGE_JSON


def test_a_pin_already_current_writes_and_relocks_nothing(package_json: Path) -> None:
    web, _ = _web([(OLD, "Current")], {OLD})
    locked: list[bool] = []

    assert bump(web, None, package_json=package_json, lock=lambda: locked.append(True)) == (OLD, OLD, [])
    assert locked == []


def test_a_full_sha_is_pinned_short(package_json: Path) -> None:
    web, _ = _web([], {"9a74c82"})

    _, new, _ = bump(web, "9a74c82" + "f" * 33, package_json=package_json, lock=lambda: None)

    assert new == "9a74c82"


def test_the_notes_link_each_commit_and_the_comparison() -> None:
    text = notes(OLD, "9a74c82", [Commit("b0c604f", "Make modal dialogs aria-modal")])

    assert "compare/b8c1614...9a74c82" in text
    assert "- [`b0c604f`](https://github.com/Effect-TS/ui/commit/b0c604f) Make modal dialogs aria-modal" in text


def test_main_writes_the_notes_for_the_pull_request(package_json: Path, tmp_path: Path) -> None:
    web, _ = _web([("9a74c82", "Newer")], {"9a74c82"})
    written = tmp_path / "notes.md"

    assert bump_effect_ui.main(["--notes", str(written)], web=web, package_json=package_json, lock=lambda: None) == 0
    assert "`9a74c82`" in written.read_text(encoding="utf-8")


def test_main_says_whether_a_newer_snapshot_exists(package_json: Path, capsys: pytest.CaptureFixture[str]) -> None:
    web, _ = _web([("9a74c82", "Newer")], {"9a74c82"})

    assert bump_effect_ui.main(["--check"], web=web, package_json=package_json) == 0
    assert '"behind": true' in capsys.readouterr().out


def test_main_reports_a_refused_bump_and_fails(package_json: Path) -> None:
    web, _ = _web([], set())

    assert bump_effect_ui.main(["1234567"], web=web, package_json=package_json, lock=lambda: None) == 1


@pytest.mark.integration
def test_the_live_newest_snapshot_is_published() -> None:
    web = bump_effect_ui.live()

    assert bump_effect_ui.published(web, newest_published(web))
