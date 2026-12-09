import { Schema } from "effect"

/**
 * The one thing worth offering for a failure: `Remedy` in `adapters/inbound/remedies.py`.
 * The condition says what went wrong; this says what the page (`action`) or a
 * terminal (`command`) can do about it.
 */
export const Remedy = Schema.Struct({
  action: Schema.Literals(["authorize", "renew", "settings", "retry", "link"]).annotate({
    description:
      "What the page offers: start the platform login, renew its session from the browser, open Settings, ask again, or follow `url` off the app.",
  }),
  label: Schema.String.annotate({ description: "The control's words: 'Apply for API access'." }),
  url: Schema.String.annotate({ description: "Where a link goes; empty for every other action." }),
  platform: Schema.String.annotate({
    description: "Whose login an authorize starts, or whose session a renew: 'yahoo'; empty otherwise.",
  }),
  command: Schema.String.annotate({
    description: "What a terminal does instead, or empty where it has nothing to run.",
  }),
}).annotate({ identifier: "Remedy" })

export type Remedy = typeof Remedy.Type
