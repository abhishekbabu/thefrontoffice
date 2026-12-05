---
name: adding-a-competition
description: Add a new competition or fantasy platform to The Front Office. Use when wiring up a new league provider (the Premier League, ESPN, a second NBA platform), when a competition needs a capability the shared models lack, or when deciding where competition-specific logic belongs.
---

# Adding a Competition

This codebase exists to make this a small change. A competition is a provider
plus a prompt — no entry point, renderer or UI should learn its name.
Adding a *feature* every competition may offer is the other axis: see
`building-a-feature`.

A **competition** is what a fantasy game is played over: the NBA, the NFL, the
Premier League. A **sport** is basketball, football or soccer, and one sport can
have several competitions, so the sport is an attribute rather than an identity.
A **platform** is where the fantasy leagues live. The registry is keyed by
competition and platform, because either alone collides: one competition runs on
several platforms, and one platform hosts several competitions of a sport.

## The five pieces

1. **Provider** — `adapters/outbound/competitions/<competition>/<platform>.py` (or a `<platform>/` package), implementing
   `CompetitionProvider` from `domain/ports.py`. The filename is the platform that
   owns the **league**, not every platform the competition reads from: NBA leagues
   live on Yahoo, so the provider is `nba/yahoo/` even though it also reads
   Sleeper for both stats and projections. Naming it this way leaves room for
   the same competition on a second platform — `nba/sleeper.py` beside
   `nba/yahoo/`.
   - `list_leagues() -> list[LeagueRef]`
   - `build_context(league_id) -> CompetitionContext`
   - `roster(league_id) -> list[PlayerCard]` — cheap; no projections or
     candidate pool
   - no identity: its key, label, sport and platform are the registry entry's
2. **Prompt template** in the competition's own `prompt.py`, beside its
   provider, rendered by `build_context`. Name it `<SPORT>_<REPORT>_PROMPT`.
   Its field guidance names only fields of the answer format it is read
   against (`application/formats.py`) — the schema itself is what the model
   is held to.
3. **Registration** — one `CompetitionEntry` in `bootstrap.py`: its identity,
   a `provider` returning the provider's class (imported lazily), the settings
   fields it `needs`, and a `build` that is handed the entry, constructs the
   platform clients from its settings and hands them in — a provider never
   builds its own. What it can do (`entry.can(TradeProvider)`, and so
   on for each port) is read off the ports that class implements; there is
   nothing to declare.
4. **Tests** — a fake platform client, and assertions on the *prompt content*:
   this is where the league rules actually live.

## Where other platforms go

A competition usually reads from more than one platform. Only the league platform
names a file; everything else is a role-named helper beside the provider:

```text
competitions/nba/yahoo/          provider — Yahoo owns the league
competitions/nba/projections.py  projected totals, read from Sleeper
competitions/nba/form.py         recent form, read from Sleeper
competitions/nba/week.py         the matchup week, its real games read from Sleeper
competitions/nba/context.py      prompt lines, built from both
competitions/nfl/sleeper/        provider — Sleeper owns the league
competitions/nfl/lineup.py       optimal lineup, computed from projections
```

Name helpers for what they produce, not where the data came from. A file called
`sleeper.py` under two different competitions would mean two different things.

## Where the provider's own work goes

A provider answers separable questions, and past a few hundred lines they stop
fitting in one file. Football, FPL and basketball are all split the same way, and
a new competition should reach for the same names before inventing others:

```text
competitions/<competition>/<platform>.py  the port, delegating — leagues, identity, lookups
competitions/<competition>/week.py        the state every view of a week is derived from
competitions/<competition>/league.py      the season, the table, the fixtures, the activity
competitions/<competition>/prompt.py      gathered state rendered as the text a model reads
competitions/<competition>/views.py       how a player reads: a table row, the drawer on him
competitions/<competition>/rules.py       the facts every one of them shares
```

`week.py` is the base: nothing in it imports the others but `rules.py`, so `league.py` and
`prompt.py` can both build on it without a cycle. Nothing in `prompt.py`
decides anything — the provider fetches and the prompt describes.

Split when a provider outgrows one file, not on the way in.

Test modules mirror whatever the source ends up as — `nfl/week.py` is tested in
`tests/adapters/outbound/competitions/nfl/test_week.py` — with the fakes they share
in `tests/support/<competition>.py`.

## Rules

**Never name a provider in an entry point.** The CLI, the web UI and the help
text all read `bootstrap.py`. If you are editing `adapters/inbound/` to add a
competition, the design has been bypassed.

**`needs` must be honest.** The entry's settings fields decide whether it is
configured and what the "not configured" message asks for, and that gate decides
whether its provider is built at all: a user who does not play the competition
is never asked to log in to its platform. List the fields the provider actually
needs, and nothing else; a login goes in `login`, a check that it holds in `check_ready`.

**Widen the shared models; do not fork them.** `Move`, `ScoutReport` and
`TradeVerdict` are deliberately competition-neutral. If a competition needs a field they
lack, add it there and name it in the league's own vocabulary — `gains`, not
`categories_gained`. A second report type means a second renderer and a second
UI path.

**Compute what is computable.** Anything with an exact answer — an optimal
lineup, projected category totals, a transfer budget — belongs in code, handed
to the model as a fact to endorse or overrule. The model's job is judgement:
whether a projection is trustworthy, whether a matchup is bad, whether an injury
designation is real. See `adapters/outbound/competitions/nfl/lineup.py`.

**Degrade, do not fail.** Enrichment that goes missing (trending players,
projections out of season, a matchup that has not started) should reduce the
prompt and say so, not raise. Reserve exceptions for things that make the answer
wrong: no team in the league, an unresolvable player in a trade.

## What each platform already taught us

**FPL.** The only platform that is also its own stats provider: one
`bootstrap-static` call carries prices, `ep_next` and expected goals, so it joins
no names and needs no second source. Money stays in tenths of a million until
displayed — transfer affordability is exact arithmetic. `my-team/{id}` is the one
authenticated endpoint and is deliberately unused; everything in it derives from
the public history (`free_transfers`). Head-to-head leagues live in their own
list, so read both. No trade path: managers transfer against the market.

**Sleeper.** Public and keyless, and used by two competitions. Out of season it
publishes no fixtures at all, so a warning that fires on every player is about
the calendar rather than the team — only flag a missing game when others have one.

**Yahoo.** Reviews each application before granting Fantasy API access, and an
unapproved one gets a valid token every endpoint refuses. Never trigger its
OAuth flow implicitly; it blocks on a browser click.

## Joining players across platforms

Fantasy platforms and stats providers rarely share identifiers. When joining by
name (`adapters/outbound/competitions/nba/projections.py` is the worked example):

- Normalize accents, punctuation and generational suffixes. A hyphen separates
  words (`Karl-Anthony` → `karl anthony`); an apostrophe does not (`De'Aaron` →
  `deaaron`).
- Refuse ambiguity. Two players sharing a surname must resolve to *neither*, not
  to whichever was indexed first.
- An unmatched player carries no data rather than borrowing someone else's.
- Measure the match rate against live data before trusting it.

## Reuse before you write

Check these before implementing anything a competition "needs":

| Need | Use |
|------|-----|
| Match a player name across platforms | `competitions/names.py` — `NameIndex`, `normalize_name` |
| Resolve the players in a trade | `competitions/trades.py` — `resolve_sides` |
| Retry a flaky platform call | `platforms/retry.py` — `RetryPolicy`, handed in by `bootstrap` |
| Fetch many cached responses at once | `platforms/http.py` — `fetch_many` |
| Cache a platform response | `adapters/outbound/cache.py` — `DiskCache` |
| Talk to a public JSON API | `platforms/http.py` — `JsonApiClient` |

If a second competition needs something the first already does, extract it into one of
those modules rather than copying it. Extract on the second instance, not the
third.

## Trades

Trade support is separate: implement `TradeProvider.build_trade_context`, and the
entry offers trades because its provider now implements the port. The engine, the prompt structure and
the verdict model are already shared.

## Checklist

- [ ] `just check` passes (lint, types, tests, 95% coverage floor)
- [ ] No adapter named in `domain/`, `application/` or `adapters/inbound/`
- [ ] Prompt assertions cover the league rules, not just that a string exists
- [ ] Out-of-season and unconfigured paths both tested
