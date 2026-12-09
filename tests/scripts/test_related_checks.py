"""Tests for the commit-time selection: a commit runs the tests its files touch, and widens only when it must."""

import sys
from collections.abc import Sequence
from pathlib import Path

import related_checks as checks


def _write(root: Path, path: str, body: str = "") -> None:
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(body, encoding="utf-8")


def _tree(root: Path) -> Path:
    _write(root, "tests/conftest.py", "from support.stores import store\n")
    _write(root, "tests/test_architecture.py")
    _write(root, "tests/support/__init__.py")
    _write(root, "tests/support/stores.py")
    _write(root, "tests/support/nba.py", "from thefrontoffice.domain.models.player import Player\n")
    _write(root, "tests/support/wiring.py", "from support import nba\n")
    _write(root, "tests/application/test_accuracy.py")
    _write(root, "tests/application/test_briefing.py", "from thefrontoffice.application import accuracy\n")
    _write(root, "tests/domain/test_season.py", "from support.wiring import wiring\n")
    _write(root, "tests/domain/models/test_player.py")
    _write(root, "tests/adapters/conftest.py", "from thefrontoffice.adapters.cache import (\n    DiskCache,\n)\n")
    _write(root, "tests/adapters/test_cache.py")
    _write(root, "tests/scripts/test_clean.py", "import clean\n")
    return root


class Recorder:
    def __init__(self, code: int = 0) -> None:
        self.code = code
        self.calls: list[tuple[list[str], Path]] = []

    def __call__(self, command: Sequence[str], cwd: Path) -> int:
        self.calls.append((list(command), cwd))
        return self.code


# ── Python selection ────────────────────────────────────────────────────


def test_a_module_selects_its_mirror_its_importers_and_the_layering_rules(tmp_path: Path) -> None:
    selection = checks.select_python(["src/thefrontoffice/application/accuracy.py"], _tree(tmp_path))

    assert not selection.everything
    assert set(selection.targets) == {
        "tests/application/test_accuracy.py",
        "tests/application/test_briefing.py",
        "tests/test_architecture.py",
    }


def test_a_module_reached_through_a_support_helper_selects_the_helpers_importers(tmp_path: Path) -> None:
    selection = checks.select_python(["src/thefrontoffice/domain/models/player.py"], _tree(tmp_path))

    assert set(selection.targets) == {
        "tests/domain/models/test_player.py",
        "tests/domain/test_season.py",
        "tests/test_architecture.py",
    }


def test_a_module_a_conftest_imports_selects_that_conftests_directory(tmp_path: Path) -> None:
    selection = checks.select_python(["src/thefrontoffice/adapters/cache.py"], _tree(tmp_path))

    assert set(selection.targets) == {"tests/adapters", "tests/test_architecture.py"}


def test_a_staged_test_runs_itself_and_a_staged_conftest_its_directory(tmp_path: Path) -> None:
    staged = ["tests/application/test_accuracy.py", "tests/adapters/conftest.py"]

    selection = checks.select_python(staged, _tree(tmp_path))

    assert set(selection.targets) == {"tests/application/test_accuracy.py", "tests/adapters"}


def test_a_script_selects_its_mirror_and_importers(tmp_path: Path) -> None:
    selection = checks.select_python(["scripts/clean.py"], _tree(tmp_path))

    assert selection.targets == ("tests/scripts/test_clean.py",)


def test_a_support_module_the_root_conftest_imports_selects_everything(tmp_path: Path) -> None:
    assert checks.select_python(["tests/support/stores.py"], _tree(tmp_path)).everything


def test_project_files_and_the_root_conftest_select_everything(tmp_path: Path) -> None:
    root = _tree(tmp_path)

    for path in ("pyproject.toml", "uv.lock", "tests/conftest.py"):
        assert checks.select_python([path], root).everything


def test_windows_separators_are_read_as_paths(tmp_path: Path) -> None:
    selection = checks.select_python(["scripts\\clean.py"], _tree(tmp_path))

    assert selection.targets == ("tests/scripts/test_clean.py",)


def test_a_mirror_that_does_not_exist_is_not_selected(tmp_path: Path) -> None:
    selection = checks.select_python(["src/thefrontoffice/application/untested.py"], _tree(tmp_path))

    assert selection.targets == ("tests/test_architecture.py",)


def test_a_package_init_selects_every_importer_of_its_submodules(tmp_path: Path) -> None:
    selection = checks.select_python(["src/thefrontoffice/application/__init__.py"], _tree(tmp_path))

    assert set(selection.targets) == {"tests/application/test_briefing.py", "tests/test_architecture.py"}


def test_module_names_follow_the_import_roots() -> None:
    assert checks.module_name(checks.PurePosixPath("src/thefrontoffice/a/b.py")) == "thefrontoffice.a.b"
    assert checks.module_name(checks.PurePosixPath("tests/support/__init__.py")) == "support"
    assert checks.module_name(checks.PurePosixPath("scripts/clean.py")) == "clean"
    assert checks.module_name(checks.PurePosixPath("web/vite.config.ts")) is None
    assert checks.module_name(checks.PurePosixPath("docs/x.py")) is None


# ── Python run ──────────────────────────────────────────────────────────


def test_pytest_runs_on_the_selection_without_coverage(tmp_path: Path) -> None:
    run = Recorder()

    code = checks.main(["python", "scripts/clean.py"], root=_tree(tmp_path), run=run)

    assert code == 0
    assert run.calls == [([sys.executable, "-m", "pytest", "-q", "tests/scripts/test_clean.py"], tmp_path)]


def test_everything_runs_the_whole_suite(tmp_path: Path) -> None:
    run = Recorder()

    checks.main(["python", "uv.lock"], root=_tree(tmp_path), run=run)

    assert run.calls == [([sys.executable, "-m", "pytest", "-q"], tmp_path)]


def test_nothing_related_runs_nothing(tmp_path: Path) -> None:
    run = Recorder()

    assert checks.main(["python", "tests/support/notes.txt"], root=_tree(tmp_path), run=run) == 0
    assert run.calls == []


def test_a_failing_run_fails_and_an_empty_collection_does_not(tmp_path: Path) -> None:
    root = _tree(tmp_path)

    assert checks.main(["python", "scripts/clean.py"], root=root, run=Recorder(1)) == 1
    assert checks.main(["python", "scripts/clean.py"], root=root, run=Recorder(checks.PYTEST_NO_TESTS)) == 0


def test_an_unknown_kind_is_a_usage_error(tmp_path: Path) -> None:
    run = Recorder()

    assert checks.main([], root=tmp_path, run=run) == 2
    assert checks.main(["go"], root=tmp_path, run=run) == 2
    assert run.calls == []


# ── Web ─────────────────────────────────────────────────────────────────


def test_staged_web_files_are_linted_and_their_related_tests_run() -> None:
    plan = checks.plan_web(["web/src/lib/days.ts", "web/src/panels/today.tsx", "web/src/index.css"])

    assert plan == checks.WebPlan(
        whole_lint=False,
        lint=("src/lib/days.ts", "src/panels/today.tsx"),
        every_test=False,
        related=("src/lib/days.ts", "src/panels/today.tsx"),
    )


def test_a_lint_rule_or_lint_config_lints_the_whole_tree() -> None:
    assert checks.plan_web(["web/lint/layout.ts"]).whole_lint
    assert checks.plan_web(["web/.oxlintrc.json"]).whole_lint
    assert not checks.plan_web(["web/.oxlintrc.json"]).related


def test_test_config_runs_every_web_test() -> None:
    plan = checks.plan_web(["web/vite.config.ts"])

    assert plan.every_test
    assert plan.lint == ("vite.config.ts",)
    assert plan.related == ()


def test_the_workspace_lockfile_or_manifest_lints_and_tests_the_whole_ui() -> None:
    for staged in ("pnpm-lock.yaml", "pnpm-workspace.yaml"):
        plan = checks.plan_web([staged])

        assert plan.whole_lint
        assert plan.every_test


def test_web_commands_run_inside_web_with_two_workers(tmp_path: Path) -> None:
    run = Recorder()

    code = checks.run_web(["web/src/lib/days.ts"], tmp_path, run, "pnpm")

    assert code == 0
    assert run.calls == [
        (["pnpm", "exec", "oxlint", "--no-error-on-unmatched-pattern", "src/lib/days.ts"], tmp_path),
        (
            ["pnpm", "exec", "vitest", "related", "--run", "--maxWorkers=2", "--passWithNoTests", "src/lib/days.ts"],
            tmp_path,
        ),
    ]


def test_whole_lint_and_every_test_use_the_full_commands(tmp_path: Path) -> None:
    run = Recorder(1)

    code = checks.run_web(["web/package.json"], tmp_path, run, "pnpm")

    assert code == 1
    assert run.calls == [
        (["pnpm", "lint"], tmp_path),
        (["pnpm", "exec", "vitest", "run", "--maxWorkers=2"], tmp_path),
    ]


def test_without_pnpm_the_web_check_fails(tmp_path: Path) -> None:
    run = Recorder()

    assert checks.run_web(["web/src/lib/days.ts"], tmp_path, run, None) == 1
    assert run.calls == []


def test_main_runs_the_web_check_from_the_web_directory(tmp_path: Path) -> None:
    run = Recorder()

    checks.main(["web", "web/.oxlintrc.json"], root=tmp_path, run=run, which=lambda name: f"/bin/{name}")

    assert run.calls == [(["/bin/pnpm", "lint"], tmp_path / "web")]
