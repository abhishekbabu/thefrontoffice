# The Front Office — Agent Rules

Project overview, setup, architecture and commands live in [`README.md`](README.md).
This file is only the rules an agent needs that the README does not already state.
Skills live in [`.agents/skills/`](.agents/skills/); [`.agents/AGENTS.md`](.agents/AGENTS.md) is the index.

## Before committing

`just check` (lint, format, types, tests), `just check-web` and
`just check-server` must pass; CI runs all three. Commit hooks lint, type check and run only the related tests.

Update `README.md` in the same commit when behavior, commands, dependencies or
environment variables change. Prose documentation lives there and in this file;
do not add new doc files.

## Hard rules

**Errors.** Services never signal failure by return value — no `None`, no `[]`,
no `"❌ ..."` string, none of which a caller can tell from a real result. Raise a
`FrontOfficeError` subclass — a platform's from its own `platforms/<p>/errors.py`,
never the domain's; an empty list is an *answer*, a failed request is not. No `print` or `sys.exit` outside
`adapters/inbound/` — exiting takes down a request and leaves nothing to render.
Only inbound adapters render errors. `raise ... from e`, and log before raising
through a module-level `logger = logging.getLogger(__name__)`.

**Dates and times.** Never naive `datetime.now()` or `date.today()` for anything
persisted or compared — store aware UTC, convert at the comparison. Basketball
anchors to `PACIFIC`, because the league schedules by Pacific and a local clock
shifts the day boundary. Parse platform timestamps via `platforms/timestamps.parse_utc`,
which reads a naive one as UTC and converts the rest to it. Keep a date label
(`ScheduledGame.date`, for window tests) distinct from an instant: Sleeper
publishes no tip-off time, so whether a game has happened is settled by its date
against today, and only a game today reads its `status`.

**Naming.** `<Platform>Client` for API clients, `<Platform><Competition>Provider` for
providers, `<Verb>Engine` for use cases, `<What>Error` for domain errors.
Competition-specific constants lead with it: `NBA_SCOUT_PROMPT`,
`MOCK_NFL_REPORT`. The word for a set of players a manager owns is **roster**,
everywhere. Test modules mirror the module they cover.

Under `adapters/outbound/competitions/<competition>/`, the provider module or package is named for the
platform that owns the **league** — `nba/yahoo/`, `nfl/sleeper/` — and is the only one naming its types:
the rules beside it read the competition's own `model.py`, so a second league platform is one more provider
(the Premier League is exempt: FPL is the game itself). Other
platforms a competition reads from are role-named helpers (`projections.py`, `lineup.py`), never a second file named after a platform. A provider that
outgrows one file splits the same way each time — `week.py` (state), `views.py` (how a player reads), `drawer.py` (the player drawer),
`league.py` (season, table), `prompt.py` (model text), `rules.py` (shared facts) — leaving the port behind.

**Types.** Avoid `Any`; prefer builtin generics and PEP 604 unions, which ruff's
`UP` rules enforce. yahoofantasy is read as `Any` (`replace-imports-with-any`), and only inside
`platforms/yahoo/`, which reads it into its own `types.py`. There is no `type: ignore` anywhere —
fix the type, the fake or the port instead, and disable no check globally.

**Yahoo.** Responses go through our own `DiskCache`, keyed by Yahoo path (`yahoo/paths.py`), not the
SDK's store: `make_request` is the only fetch that parallelises safely and the vendor's `_load` takes no expiry.
The scoreboard alone serves its stored copy when a refresh fails. The SDK raises
requests' own exceptions, which escape as a 500 unless passed through `yahoo.client.call` (retry, then `translate`).
`YahooAuth` logs in and finds leagues — never implicitly: non-interactive callers use `ensure_authorized`.
`YAHOO_SOURCE=browser` reads what the sync bookmark captured (`yahoo/capture.py`), which plans from `paths.py`:
a new read goes there, never as a path string of its own, or the bookmark never fetches it.

**Chat history is resent every turn.** Seed follow-ups with a briefing, not the
generation prompt, and say what was left out.

**Player identity across platforms.** Yahoo and Sleeper share no identifier, so
basketball joins by normalized name — twice, in `competitions/nba/projections.py` and
`competitions/nba/form.py`. Never guess: an ambiguous surname must resolve to nothing
rather than to whichever player was indexed first, and an unmatched player
carries no line rather than borrowing someone else's.

**AI calls.** A strong model analyses, a fast one parses: Gemini 2.5 Pro/Flash,
or each Groq/OpenRouter provider's configured pair. Never a `-preview` model.
Answers are Pydantic models — schema-enforced where the model can, otherwise
validated with one repair — never prose to be regex'd. Gemini's schema cannot
be combined with Search, hence the trade path's second structuring pass.

**Dependencies.** Anything imported directly gets declared directly, never
relied on transitively. Bound both ends (`>=X.Y.Z,<NEXT_MAJOR`), then `just lock`.
System CLIs go in the `Brewfile`. Use `just install` / `just lock` (`uv sync`) —
`uv pip install` ignores `uv.lock`.

**Portability.** Never hardcode `.venv/bin/...` or `.venv/Scripts/...`; `uv run`
resolves it everywhere. No POSIX-only commands in tooling and no `strftime`
dash-modifiers (`%-d`) — both are glibc-only and the project supports Windows.
Format dates through `competitions/dates.py`; put scripts in `scripts/`.

**Secrets.** Never commit `.env`, `.yahoofantasy`, or any `.*_cache/`. Read
config through the `settings` singleton, never `os.getenv` at a call site.
`config/env_file.py` is the only writer: it accepts only keys `AppSettings`
declares, and edits line by line so comments survive. Secrecy and group are marked
on the `AppSettings` field, never listed beside it; a secret is reported as present,
never by value (`EnvFile.describe`). A write reloads `settings` in place.

**UI.** The API returns the domain models themselves — never a parallel response
type for something `domain/models/` already models. Routes take every collaborator
from the `Wiring` they are built with; `data.py` stays free of any web framework. The web reads
the TS contract (`@fo/api`), which owns the models: change its Schema, then the Python model to match, then `just contract-shapes`.
Without `GOOGLE_API_KEY` nothing needing a model is offered, rather than refused. Never ship a canned report.

`panels/` holds one page each; a second caller moves a component to `components/ui/`
(primitives) or `components/league/` (app widgets), never a file shared with
whatever else had no home. Reach for `ui/` before writing a card, table, loading state or
control: those drifted per panel, and waiting should look the same everywhere.
The UI is Effect UI (`node_modules/@effect/ui/AGENTS.md`); reads are `lib/queries/`, writes
`Command.Service`s. Controls are `IconButton`, whose one required `label` is both tooltip and
accessible name. Motion is CSS (`animate-*` in `index.css`, `$.viewTransition`).

In `web/`, color comes only from semantic tokens (`bg-card`,
`text-muted-foreground`) — never a raw Tailwind palette utility, which cannot
follow a palette change. Every token is one `light-dark(light, dark)` pair, so a
palette is a `themes.css` block plus a `registry.ts` entry and no component
change. Status colors are deliberately shared across palettes: they encode
meaning, are tuned for color-blind legibility, and clear
WCAG AA against their own ground. State carried in color must also be carried
in text or shape.

**Extract on the second instance.** This app is deliberately shaped so competitions
and platforms differ only where they genuinely differ; everything else is
shared. When you find yourself writing something a second time, extract it then
— not on the third. Existing seams:

- `adapters/outbound/cache.py` — the disk cache platforms and `storage/` share: a directory holding one
  SQLite database (WAL, a row per key, upserted), read with a TTL; a stored null is a hit, not a miss.
- `adapters/outbound/platforms/` — infrastructure every platform needs: `http.py` (cached,
  retried JSON GETs; `fetch_many`, the parallel cached fetch), `retry.py` (`RetryPolicy`, and what
  counts as transient or an outage). Clients take `cache=` and `retry=` from `bootstrap`; tests pass `NO_WAIT`.
- `adapters/outbound/competitions/` — policy every competition needs: `names.py`
  (cross-platform player matching), `trades.py` (resolving a proposal).
- `domain/` — rules that hold regardless of competition or platform.

**Prefer composition to a base class.** The outbound clients share behaviors, not a shape: Yahoo
goes through a vendor SDK, while Sleeper, ESPN and FPL are plain public JSON and share
`JsonApiClient` — held as a collaborator with its own domain error, not inherited.

**Telemetry.** All of it lives in `config/telemetry.py`, called once per process
by each entry point. Never open a span by hand or import `logfire` elsewhere: the
libraries carrying the latency are auto-instrumented, which keeps tracing out of
`domain/`, `application/` and the ports. It stays inert without a token
(`send_to_logfire="if-token-present"`), so the suite and CI need no secret. Prompt
text is exported only under `LOGFIRE_CAPTURE_PROMPTS` — a prompt carries the
user's roster and leagues. Each `instrument_*` needs its matching dependency
extra, or it imports fine and raises at call time.

**Headline figures.** The model writes only an answer format (`application/formats.py`), never a
domain model: `ScoutReport.headline` and its tasks are the engine's, from the provider, with no field the model
could fill — a hallucinated rank would sit in the header as authoritative as a real one.

**Layering.** Dependencies point inward only: `domain` imports nothing else in
the package; `application` imports only `domain`; adapters implement ports;
`bootstrap.py` is the one module allowed to name a concrete implementation.
Never import an adapter from `domain/` or `application/` — if an engine needs a
capability, add a port and let `bootstrap` wire it. Engines and providers take their
collaborators — clients, settings — as required arguments; `tests/test_architecture.py` holds all of this.

**Competitions and platforms.** The registry is keyed by the pair, not the
competition: the same one runs on more than one platform, with separate credentials and
separate leagues. Address entries by `entry.key` everywhere outside the
registry; `find` accepts a bare competition only while one platform carries it.

**Adding a competition or a feature.** See the `adding-a-competition` and `building-a-feature`
skills: model → optional port → shared seam → per-competition providers, gated by port or field
presence, never by a competition, sport or platform name. Never name a provider in an entry point,
nor put competition specifics in `domain/`, `application/` or the inbound adapters. Widen the shared
models in the league's own vocabulary — `gains`, not `categories_gained`.

## Testing

Mirror the source layout: `src/thefrontoffice/<path>/<module>.py` is tested in `tests/<path>/test_<module>.py`
(scripts in `tests/scripts/`). The default suite must stay hermetic: no network, no credentials, no cache on disk.
Collaborators arrive by keyword — use the fakes in `tests/support/` (fixtures live in `conftest.py`s), never monkeypatching. Providers type each client as
its `…Source` protocol, so a fake is checked against it: fix a drifted fake, never `type: ignore` it. Anything hitting
a live API gets `@pytest.mark.integration`, which is deselected by default.

New code needs tests in the same commit.

## CI

CI runs the same `just` recipes you run locally, so a gate added to the `justfile` extends CI. A PR runs, on Linux, only
the jobs its paths reach (each job's `*_PATHS` in `ci.yml`: add a new cross-language read there); main runs all on every OS. Suites run
in parallel slices (`--shard=i/n`) — `just check-web` locally is lint, test and build there, `--frozen-lockfile` throughout. Python 3.15 is required everywhere
— `.python-version`, `requires-python`, pyrefly, ruff, CI — and `[tool.uv] required-version` keeps uv new enough to fetch it.

## TypeScript server (`packages/`, `apps/server`)

The backend is being ported to Effect v4 on Bun, route by route; the gateway (`scripts/serve.ts`) relays the rest to Python.
The rules above hold in their Effect form: failures are `Schema.TaggedError`s in the error channel, never a
return value; ports are `Context.Service`s; `apps/server` is the composition root and the only place that maps
errors to an `ErrorBody`. Layering is each `package.json`'s dependencies (`packages/architecture.test.ts`).
Only `apps/server/src/Main.ts` names Bun — everything else must run on Node, where vitest runs the suite.
Oxlint bans `console` outside `apps/`, `Date` outside `platforms/src/Timestamps.ts`, `Math.random`, `any` and
`@ts-ignore`/`@ts-expect-error`. Check Effect APIs against the installed `node_modules/effect` (its `AGENTS.md`),
never memory; the UI and server share one `effect`, pinned by the catalog in `pnpm-workspace.yaml`.

## Agent documentation and Git

`AGENTS.md` is the source of truth; `CLAUDE.md` beside it is a **symlink** — never edit or replace it.
Skills live in `.agents/skills/<name>/SKILL.md` (`name`, `description` frontmatter), found by Claude through
`.claude/skills` and by Antigravity through `.agent/rules/rules.md`. Every `AGENTS.md` stays under 200
lines; `just check-agents` enforces it. Feature branches (`feat/`, `fix/`, `chore/`, `test/`), conventional
commit subjects, a PR into `main` (the `no-commit-to-branch` hook blocks direct commits); delete merged branches.
