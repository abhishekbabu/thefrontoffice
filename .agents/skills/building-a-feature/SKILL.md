---
name: building-a-feature
description: Build a feature so it extends across platforms, leagues and sports in The Front Office. Use when adding any capability a competition may or may not have (a new view, decision, move kind, signal or panel), when choosing where its model, port and logic live, or when deciding how the UI offers it.
---

# Building a Feature

A feature is written once and implemented per competition. Nothing above a
competition's own provider learns which competition, sport or platform it is
serving: the core reads models and ports, the UI reads fields. Adding a
competition or a platform is `adding-a-competition`; this is the other axis —
adding what every competition may do.

## The shape

Build in this order; each step knows only the ones before it.

1. **Model** in `domain/models/` — what the feature *is*, in neutral words.
   Widen an existing model before adding a parallel one, and name fields in the
   league's own vocabulary (`gains`, not `categories_gained`).
2. **Port** in `domain/ports.py` — a `@runtime_checkable` `Protocol` a provider
   opts into, separate from `CompetitionProvider` unless every competition
   already answers it. Register it in `application/capabilities.py` with its
   refusal and, where the picker offers it, a `flag` — or, if its absence only
   leaves a field empty, as an enrichment in `tests/application/test_capabilities.py`,
   which holds every port to one or the other. What a competition can do
   is read off the ports its provider implements (`entry.can(Port)`); there is
   nothing to declare.
3. **Shared seam** under `adapters/outbound/competitions/<what>.py` — the policy
   that holds whatever the sport: how signals combine, what counts, what is
   refused. Each competition hands it its own numbers.
4. **Per-competition implementations** in each provider package, using the
   split names `adding-a-competition` lists (`week.py`, `views.py`, `league.py`,
   `prompt.py`, `rules.py`).

The API returns the domain model itself; the web panel renders it.

## Naming

Name by what differs, never by sport: the **scoring format** (categories,
points), the **lineup cadence** (daily, weekly, gameweek), the **move kind**
(add/drop, waiver claim, transfer, trade). `DailyLineup`, not `NbaLineup`;
`ClaimWindow`, not `SleeperWaivers`. Two sports sharing a format share the
code; one sport on two formats does not.

## Gating

- Gate by port (`isinstance(provider, Port)`, `entry.can(Port)`) or by a field
  being present — never by `competition == "nba"`, a sport, or a platform name.
  `tests/test_architecture.py` holds the core, the inbound adapters and the
  shared seams to this.
- Web panels branch only on field presence (`if (row.gains)`), never on the
  entry's key, sport or platform. A field a competition cannot fill is absent,
  and the panel shows less rather than something wrong.
- A port a provider lacks means the UI does not offer it; it is never offered
  and then refused.

## Two implementations

Implement for two competitions where it is cheap, chosen to span the axes —
categories and points, daily and weekly. The second one is what proves the
seam is shared rather than one competition's logic under a neutral name.

Where only one is cheap, ship the port with one and list each competition left
without it under **Limits** in the PR, with what it would need (a source, a
field the platform lacks). Never fake a second with numbers a platform does not
publish.

## Reuse first

Before writing a seam, check those under `competitions/`: `teammates.py`
(with/without splits), `injuries.py` and `availability.py` (status, return,
will he play), `news.py` (per-player news), `trades.py` (resolving a proposal),
`worth.py` (form beside outlook), `tasks.py` (the week's to-do list),
`names.py` (cross-platform matching). Extract on the second instance, not the
third.

## Fantasy rules every feature keeps

- Advice never rests on projections alone: news, role, matchup and form too.
- Every pickup is labelled streamer or keeper.
- Untouchables are never traded or dropped.

## Checklist

- [ ] Model in `domain/models/`, port in `domain/ports.py`, row in `CAPABILITIES`
- [ ] Shared policy in one `competitions/<what>.py`; providers hand it numbers
- [ ] No competition, sport or platform literal compared outside a provider
- [ ] Panels branch on field presence only
- [ ] Two competitions implemented, or the gaps listed under Limits
- [ ] Tests for the seam with fakes, and for each implementation
