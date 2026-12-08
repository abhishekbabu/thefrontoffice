"""Move the UI's Effect UI pin to a newer snapshot of Effect-TS/ui.

`@effect/ui` and `@effect/ui-kit` are not on npm: `web/package.json` installs
both from pkg.pr.new at one commit of Effect-TS/ui's `main`. A bump is a
deliberate change — an experimental library, read commit by commit — so this
makes one the same way every time:

- with no SHA, it takes the newest commit on `main` whose snapshot of both
  packages was published (pkg.pr.new skips some commits);
- it checks the snapshot of both packages exists before writing anything;
- it rewrites both URLs, relocks with pnpm, and lists the upstream commits
  since the old pin, for the pull request a bump goes in.

Run with `just bump-effect-ui [sha]`. `--notes FILE` writes the commit list
there as Markdown (the scheduled workflow puts it in the PR it opens); `--check`
only says whether a newer snapshot exists.
"""

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PACKAGE_JSON = ROOT / "web" / "package.json"

REPO = "Effect-TS/ui"
PACKAGES = ("@effect/ui", "@effect/ui-kit")
SNAPSHOT = "https://pkg.pr.new/Effect-TS/ui/{package}@{sha}"
PINNED = re.compile(r"https://pkg\.pr\.new/Effect-TS/ui/(@effect/ui(?:-kit)?)@([0-9a-f]{7,40})")

# How far back on `main` to look for the newest commit with a snapshot.
SEARCHED = 30


class BumpError(Exception):
    """Why a bump could not be made, said to whoever ran it."""


@dataclass(frozen=True)
class Commit:
    """One upstream commit: its short SHA and the first line of its message."""

    sha: str
    subject: str


@dataclass(frozen=True)
class Web:
    """Everything a bump reaches over the network, so a test can answer instead."""

    get_json: Callable[[str], object]
    exists: Callable[[str], bool]


def live() -> Web:
    """The real network: GitHub's API and pkg.pr.new."""

    def get_json(url: str) -> object:
        response = requests.get(url, headers={"Accept": "application/vnd.github+json"}, timeout=30)
        response.raise_for_status()
        return response.json()

    def exists(url: str) -> bool:
        return requests.head(url, allow_redirects=True, timeout=30).ok

    return Web(get_json=get_json, exists=exists)


def pinned(package_json: str) -> str:
    """The SHA both packages are pinned to; an error when they disagree or are missing."""
    shas = dict(PINNED.findall(package_json))
    if set(shas) != set(PACKAGES):
        raise BumpError(f"web/package.json does not pin both of {', '.join(PACKAGES)} to pkg.pr.new.")
    if len(set(shas.values())) != 1:
        raise BumpError(f"web/package.json pins the packages to different commits: {shas}.")
    return next(iter(shas.values()))


def repinned(package_json: str, sha: str) -> str:
    """`package_json` with both packages pinned to `sha`."""
    return PINNED.sub(lambda m: SNAPSHOT.format(package=m.group(1), sha=sha), package_json)


def published(web: Web, sha: str) -> bool:
    """Whether pkg.pr.new holds the snapshot of both packages at `sha`."""
    return all(web.exists(SNAPSHOT.format(package=package, sha=sha)) for package in PACKAGES)


def _commits(payload: object) -> list[Commit]:
    """GitHub's commit objects, as short SHAs and subjects."""
    if not isinstance(payload, list):
        raise BumpError("GitHub answered with something other than a list of commits.")
    found: list[Commit] = []
    for item in payload:
        if isinstance(item, dict) and isinstance(item.get("sha"), str) and isinstance(item.get("commit"), dict):
            message = item["commit"].get("message", "")
            found.append(Commit(sha=item["sha"][:7], subject=str(message).splitlines()[0] if message else ""))
    return found


def newest_published(web: Web) -> str:
    """The newest commit on `main` with a snapshot of both packages."""
    recent = _commits(web.get_json(f"https://api.github.com/repos/{REPO}/commits?sha=main&per_page={SEARCHED}"))
    for commit in recent:
        if published(web, commit.sha):
            return commit.sha
    raise BumpError(f"None of the last {SEARCHED} commits on {REPO} main has a pkg.pr.new snapshot of both packages.")


def since(web: Web, old: str, new: str) -> list[Commit]:
    """The upstream commits after `old` up to `new`, newest first."""
    payload = web.get_json(f"https://api.github.com/repos/{REPO}/compare/{old}...{new}")
    commits = payload.get("commits") if isinstance(payload, dict) else None
    return list(reversed(_commits(commits)))


def notes(old: str, new: str, commits: Sequence[Commit]) -> str:
    """The commit list a bump's pull request carries, as Markdown."""
    lines = [
        f"Effect UI snapshot `{old}` → `{new}`: {len(commits)} upstream commits "
        f"([compare](https://github.com/{REPO}/compare/{old}...{new})).",
        "",
    ]
    lines += [f"- [`{c.sha}`](https://github.com/{REPO}/commit/{c.sha}) {c.subject}" for c in commits]
    return "\n".join(lines) + "\n"


def relock() -> None:
    """Resolve the new URLs into the workspace's `pnpm-lock.yaml`. `shell=False`, so it runs the same on Windows."""
    pnpm = "pnpm.cmd" if sys.platform == "win32" else "pnpm"
    subprocess.run([pnpm, "install"], cwd=PACKAGE_JSON.parent, check=True)


def bump(
    web: Web,
    sha: str | None,
    *,
    package_json: Path = PACKAGE_JSON,
    lock: Callable[[], None] = relock,
) -> tuple[str, str, list[Commit]]:
    """Pin both packages to `sha`, or the newest published commit; returns the old SHA, the new and the commits between."""
    text = package_json.read_text(encoding="utf-8")
    old = pinned(text)
    new = sha[:7] if sha else newest_published(web)
    if not published(web, new):
        raise BumpError(f"pkg.pr.new has no snapshot of both packages at {new}.")
    if new == old:
        return old, new, []
    package_json.write_text(repinned(text, new), encoding="utf-8")
    lock()
    return old, new, since(web, old, new)


def main(
    argv: Sequence[str] | None = None,
    web: Web | None = None,
    *,
    package_json: Path = PACKAGE_JSON,
    lock: Callable[[], None] = relock,
) -> int:
    parser = argparse.ArgumentParser(description="Pin the UI's Effect UI snapshot to a newer commit.")
    parser.add_argument("sha", nargs="?", help="an Effect-TS/ui commit; the newest published one on main if left out")
    parser.add_argument("--notes", type=Path, help="write the upstream commits since the old pin here, as Markdown")
    parser.add_argument("--check", action="store_true", help="only say whether a newer snapshot exists")
    args = parser.parse_args(argv)
    web = web or live()
    try:
        if args.check:
            old = pinned(package_json.read_text(encoding="utf-8"))
            new = newest_published(web)
            print(json.dumps({"pinned": old, "newest": new, "behind": old != new}))
            return 0
        old, new, commits = bump(web, args.sha, package_json=package_json, lock=lock)
    except (BumpError, requests.RequestException, subprocess.CalledProcessError) as e:
        print(f"  Could not bump Effect UI: {e}", file=sys.stderr)
        return 1
    if old == new:
        print(f"  Effect UI is already pinned to {new}.")
        return 0
    print(f"  Effect UI {old} → {new}, {len(commits)} upstream commits.")
    if args.notes:
        args.notes.write_text(notes(old, new, commits), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
