import { Schema } from "effect"
import { Instant } from "./Time"

/** One response a browser fetched: its body and nothing of the session that fetched it. */
export const CapturedResponse = Schema.Struct({
  path: Schema.String.check(Schema.isMaxLength(1024)),
  status: Schema.Int,
  body: Schema.String,
}).annotate({
  identifier: "CapturedResponse",
  description: "One response a browser fetched: its body and nothing of the session that fetched it.",
})

export type CapturedResponse = typeof CapturedResponse.Type

/** What one round of a browser sync hands over. */
export const Capture = Schema.Struct({
  profile: CapturedResponse,
  responses: Schema.Array(CapturedResponse).check(Schema.isMaxLength(2000)),
}).annotate({ identifier: "Capture", description: "What one round of a browser sync hands over." })

export type Capture = typeof Capture.Type

/** One response the app wants a browser to fetch. */
export const CaptureStep = Schema.Struct({
  path: Schema.String.annotate({ description: "Below the plan's `base`, exactly as fetched and as handed back." }),
  league: Schema.String.annotate({ description: "The league it belongs to; empty for one about the account." }),
}).annotate({ identifier: "CaptureStep", description: "One response the app wants a browser to fetch." })

export type CaptureStep = typeof CaptureStep.Type

/** What a browser should fetch next, given what the app already holds. */
export const CapturePlan = Schema.Struct({
  base: Schema.String.annotate({
    description: "The URL every step's path is fetched below, with the browser's session.",
  }),
  probe: Schema.String.annotate({ description: "Fetched first: anything but 200 means the browser is not signed in." }),
  steps: Schema.Array(CaptureStep),
}).annotate({
  identifier: "CapturePlan",
  description:
    "What a browser should fetch next, given what the app already holds.\n\nPlanned again after each hand-over: what one response holds (a league's\ncurrent week, its teams) decides what the next round asks for. A browser\nstops when a plan asks for nothing it has not already fetched.",
})

export type CapturePlan = typeof CapturePlan.Type

/** What one hand-over stored, and what it refused. */
export const CaptureReceipt = Schema.Struct({
  stored: Schema.Int,
  leagues: Schema.Array(Schema.String).annotate({ description: "Each league that had something stored, by key." }),
  errors: Schema.Array(Schema.String).annotate({ description: "Each response refused, with why." }),
}).annotate({ identifier: "CaptureReceipt", description: "What one hand-over stored, and what it refused." })

export type CaptureReceipt = typeof CaptureReceipt.Type

/** How the server's last read of a platform with the person's session cookie went. */
export const SessionStatus = Schema.Struct({
  fetched_at: Schema.NullOr(Instant),
  expired: Schema.Boolean.annotate({ description: "Whether the platform refused the cookie now set." }),
}).annotate({
  identifier: "SessionStatus",
  description: "How the server's last read of a platform with the person's session cookie went.",
})

export type SessionStatus = typeof SessionStatus.Type

/** One way the app can read a platform, and how to set it up, in the platform's own words. */
export const SyncMethod = Schema.Struct({
  mode: Schema.String.annotate({ description: "The value of its settings group's switch it is under: 'session'." }),
  title: Schema.String.annotate({ description: "What it is called: 'Session cookie'." }),
  problem: Schema.String.annotate({ description: "What is wrong with it now, said first; empty while nothing is." }),
  note: Schema.String.annotate({ description: "Said before its control and steps; empty where nothing is." }),
  renew: Schema.String.annotate({
    description: "The label of a control taking a fresh session from the browser; empty where none can.",
  }),
  bookmark: Schema.String.annotate({
    description: "The label of a bookmark to drag to the bookmarks bar; empty where it is none.",
  }),
  lead: Schema.String.annotate({ description: "Said just before `steps`: 'Or copy it by hand:'." }),
  steps: Schema.Array(Schema.String).annotate({
    description: "How to set it up, in order; a `backticked` span is text to find or type.",
  }),
  unfinished: Schema.Boolean.annotate({ description: "Whether it is the way in use and not yet working." }),
}).annotate({
  identifier: "SyncMethod",
  description:
    "One way the app can read a platform, and how to set it up, in the platform's own words.\n\nSettings shows the one chosen, so a second platform read from the browser\nneeds no page of its own: everything said about it comes from here.",
})

export type SyncMethod = typeof SyncMethod.Type

/** How fresh the capture is, for the page that offers the sync. */
export const CaptureStatus = Schema.Struct({
  active: Schema.Boolean.annotate({
    description: "Whether the app reads this platform from the capture rather than its API.",
  }),
  synced_at: Schema.NullOr(Instant),
  leagues: Schema.Array(Schema.String).annotate({ description: "The leagues captured this season, by name." }),
  session: Schema.NullOr(SessionStatus),
  renews: Schema.Boolean.annotate({
    description: "Whether the session cookie can be refreshed from the person's browser here.",
  }),
  mode: Schema.String.annotate({ description: "The way the platform is read now: one of `methods`' `mode`." }),
  methods: Schema.Array(SyncMethod).annotate({
    description: "Each way the platform can be read, and how to set it up.",
  }),
}).annotate({
  identifier: "CaptureStatus",
  description: "How fresh the capture is, for the page that offers the sync.",
})

export type CaptureStatus = typeof CaptureStatus.Type

/** A platform's session credential, replaced with the one the person's browser holds now. Never the value itself. */
export const RenewedSession = Schema.Struct({
  cookies: Schema.Int.annotate({ description: "How many of the browser's cookies the platform's requests now carry." }),
  changed: Schema.Boolean.annotate({ description: "Whether they differ from the ones set before." }),
}).annotate({
  identifier: "RenewedSession",
  description:
    "A platform's session credential, replaced with the one the person's browser holds now. Never the value itself.",
})

export type RenewedSession = typeof RenewedSession.Type
