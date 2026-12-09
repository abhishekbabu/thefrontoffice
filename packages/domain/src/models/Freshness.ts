import { Schema } from "effect"
import { Instant } from "./Time"

export const Access = Schema.Literals(["live", "ok", "expired", "capture"])

export type Access = typeof Access.Type

/** One kind of read a league's pages stand on, held past the time it stays fresh. */
export const StaleRead = Schema.Struct({
  what: Schema.String.annotate({ description: "What it is, in a word or two: rosters, scoreboard, players." }),
  count: Schema.Int.annotate({ description: "How many of the league's reads of this kind are stale." }),
  since: Instant.annotate({ description: "When the oldest of them was read, aware UTC." }),
}).annotate({
  identifier: "StaleRead",
  description: "One kind of read a league's pages stand on, held past the time it stays fresh.",
})

export type StaleRead = typeof StaleRead.Type

/** How current one league's reads are, for the banner every page carries. */
export const Freshness = Schema.Struct({
  session: Access.annotate({ description: "How the platform is read, and whether it last answered." }),
  as_of: Schema.NullOr(Instant),
  synced_at: Schema.NullOr(Instant),
  stale: Schema.Int.annotate({
    description: "How many of the league's reads stand on a copy held past the time it stays fresh.",
  }),
  stale_reads: Schema.Array(StaleRead).annotate({
    description: "What those stale reads are, by kind, the oldest first.",
  }),
  sync_due: Schema.Boolean.annotate({
    description:
      "Whether the person has to sync: read from their browser, there has been none, or the last is older than syncs are set to be apart. Never where the server brings the platform up to date itself.",
  }),
  renews: Schema.Boolean.annotate({
    description: "Whether the session cookie can be refreshed from the person's browser here.",
  }),
  syncs: Schema.Boolean.annotate({
    description:
      "Whether the server can fetch what is stale now, on request (`POST /api/platforms/{platform}/sync`), rather than only drop what it keeps.",
  }),
}).annotate({
  identifier: "Freshness",
  description: "How current one league's reads are, for the banner every page carries.",
})

export type Freshness = typeof Freshness.Type
