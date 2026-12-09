"""The checks a commit runs: only those related to the files it stages.

The pre-commit hooks call this with the staged paths. CI and `just check` /
`just check-web` still run everything; this keeps a commit to seconds so parallel
work is not serialised behind the whole suite.

    python  pytest on the tests related to the staged Python files, no coverage
    web     oxlint on the staged web files, vitest `related` on them

A Python test is related when it mirrors a staged module
(`src/thefrontoffice/<path>/<m>.py` -> `tests/<path>/test_<m>.py`), is itself
staged, or imports a staged module, directly or through a helper under `tests/`
(`tests/support/`). A staged or affected `conftest.py` selects its whole
directory; `pyproject.toml`, `uv.lock` or the root conftest select everything.
"""

import ast
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

PROJECT_ROOT = Path(__file__).resolve().parent.parent

Runner = Callable[[Sequence[str], Path], int]

# Staged, any of these can change what every test sees.
PYTHON_EVERYTHING = frozenset({"pyproject.toml", "uv.lock", "tests/conftest.py"})
# Any source change runs the layering rules: cheap, and the commonest slip.
ARCHITECTURE_TEST = "tests/test_architecture.py"

# Staged, these change what every web file is linted against.
WEB_WHOLE_LINT = frozenset({".oxlintrc.json", "tsconfig.json", "package.json"})
# Staged, these change how every web test runs.
WEB_EVERY_TEST = frozenset({"vite.config.ts", "tsconfig.json", "package.json"})
# The pnpm workspace's own files, at the repo root: they can move any dependency of the UI.
WORKSPACE = frozenset({"pnpm-lock.yaml", "pnpm-workspace.yaml"})

PYTEST_NO_TESTS = 5


@dataclass(frozen=True)
class Selection:
    """The tests a commit runs: `everything`, or the listed files and directories."""

    everything: bool = False
    targets: tuple[str, ...] = field(default_factory=tuple)


def _posix(path: str) -> PurePosixPath:
    return PurePosixPath(path.replace("\\", "/"))


def module_name(path: PurePosixPath) -> str | None:
    """The dotted name a file is imported by, or None for a file nothing imports."""
    parts = path.with_suffix("").parts
    if path.suffix != ".py" or len(parts) < 2:
        return None
    # `src/` is installed, and `tests/` and `scripts/` are on pytest's pythonpath.
    if parts[0] not in ("src", "tests", "scripts"):
        return None
    dotted = parts[1:]
    if dotted[-1] == "__init__":
        dotted = dotted[:-1]
    return ".".join(dotted) if dotted else None


def mirror(path: PurePosixPath) -> PurePosixPath | None:
    """The test module mirroring a source or script module."""
    if path.name == "__init__.py":
        return None
    if path.parts[:2] == ("src", "thefrontoffice"):
        return PurePosixPath("tests", *path.parts[2:-1], f"test_{path.name}")
    if path.parts[0] == "scripts":
        return PurePosixPath("tests", "scripts", *path.parts[1:-1], f"test_{path.name}")
    return None


def imported_names(source: str) -> set[str]:
    """Every dotted name a module imports, including `from m import x` as `m.x`."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _touches(names: Iterable[str], changed: set[str]) -> bool:
    return any(name == module or name.startswith(f"{module}.") for name in names for module in changed)


def select_python(paths: Sequence[str], root: Path) -> Selection:
    """The tests related to the staged Python files."""
    staged = [_posix(p) for p in paths]
    if any(str(p) in PYTHON_EVERYTHING for p in staged):
        return Selection(everything=True)

    targets: set[PurePosixPath] = set()
    changed: set[str] = set()
    for path in staged:
        if path.parts[0] == "tests" and (path.name.startswith("test_") or path.name == "conftest.py"):
            targets.add(path if path.name.startswith("test_") else path.parent)
            continue
        if (twin := mirror(path)) is not None:
            targets.add(twin)
        if (name := module_name(path)) is not None:
            changed.add(name)
        if path.parts[0] == "src":
            targets.add(PurePosixPath(ARCHITECTURE_TEST))

    imports = {
        PurePosixPath(file.relative_to(root).as_posix()): imported_names(file.read_text(encoding="utf-8"))
        for file in (root / "tests").rglob("*.py")
    }
    # A helper importing a staged module is itself staged, as far as its importers care.
    helpers = {p: names for p, names in imports.items() if not p.name.startswith("test_")}
    grew = True
    while grew:
        grew = False
        for path, names in helpers.items():
            name = module_name(path)
            if name is not None and name not in changed and _touches(names, changed):
                changed.add(name)
                grew = True

    for path, names in imports.items():
        if not _touches(names, changed):
            continue
        if path.name.startswith("test_"):
            targets.add(path)
        elif path.name == "conftest.py":
            targets.add(path.parent)

    if PurePosixPath("tests") in targets:
        return Selection(everything=True)
    # A file inside a selected directory runs with it.
    kept = (t for t in targets if (root / t).exists() and not any(d in t.parents for d in targets))
    return Selection(targets=tuple(sorted(str(t) for t in kept)))


def run_python(paths: Sequence[str], root: Path, run: Runner) -> int:
    selection = select_python(paths, root)
    if not selection.everything and not selection.targets:
        print("No related tests.")
        return 0
    code = run([sys.executable, "-m", "pytest", "-q", *selection.targets], root)
    return 0 if code == PYTEST_NO_TESTS else code


@dataclass(frozen=True)
class WebPlan:
    """What a commit runs on the front end, paths relative to `web/`."""

    whole_lint: bool
    lint: tuple[str, ...]
    every_test: bool
    related: tuple[str, ...]


def plan_web(paths: Sequence[str]) -> WebPlan:
    """Split staged `web/` paths into what to lint and which tests relate to them."""
    inside = [PurePosixPath(*_posix(p).parts[1:]) for p in paths if _posix(p).parts[:1] == ("web",)]
    names = {str(p) for p in inside}
    scripts = tuple(sorted(str(p) for p in inside if p.suffix in (".ts", ".tsx")))
    # A changed lint rule can fail any file, not just itself.
    rules = any(p.parts[0] == "lint" for p in inside)
    workspace = any(str(_posix(p)) in WORKSPACE for p in paths)
    return WebPlan(
        whole_lint=rules or workspace or bool(names & WEB_WHOLE_LINT),
        lint=scripts,
        every_test=workspace or bool(names & WEB_EVERY_TEST),
        related=tuple(s for s in scripts if s != "vite.config.ts"),
    )


def run_web(paths: Sequence[str], web: Path, run: Runner, pnpm: str | None) -> int:
    if pnpm is None:
        print("pnpm not found: install it (see README) or commit with the web hook skipped.")
        return 1
    plan = plan_web(paths)
    codes: list[int] = []
    if plan.whole_lint:
        codes.append(run([pnpm, "lint"], web))
    elif plan.lint:
        # A staged file the config ignores (the generated schema.ts) leaves nothing to lint, which is no failure.
        codes.append(run([pnpm, "exec", "oxlint", "--no-error-on-unmatched-pattern", *plan.lint], web))
    vitest = [pnpm, "exec", "vitest"]
    if plan.every_test:
        codes.append(run([*vitest, "run", "--maxWorkers=2"], web))
    elif plan.related:
        codes.append(run([*vitest, "related", "--run", "--maxWorkers=2", "--passWithNoTests", *plan.related], web))
    return max(codes, default=0)


def _subprocess(command: Sequence[str], cwd: Path) -> int:
    return subprocess.call(list(command), cwd=cwd)


def main(
    argv: Sequence[str],
    root: Path = PROJECT_ROOT,
    run: Runner = _subprocess,
    which: Callable[[str], str | None] = shutil.which,
) -> int:
    if not argv or argv[0] not in ("python", "web"):
        print("usage: related_checks.py {python|web} PATH...")
        return 2
    kind, paths = argv[0], argv[1:]
    if kind == "python":
        return run_python(paths, root, run)
    return run_web(paths, root / "web", run, which("pnpm"))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
