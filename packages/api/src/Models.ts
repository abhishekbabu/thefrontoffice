import { Schema } from "effect"
import { Instant } from "@fo/domain"
import { ErrorBody } from "./ErrorBody"
import { Subject } from "@fo/domain"
import { InboxItem, LeagueStatus } from "@fo/domain"

/** The engines' own bounds, sent so the page can say them rather than restate them. */
export const Limits = Schema.Struct({
  judged: Schema.Int.annotate({
    description: "How many free agents one judging asks about: a screen's worth of the best.",
  }),
}).annotate({
  identifier: "Limits",
  description: "The engines' own bounds, sent so the page can say them rather than restate them.",
})

export type Limits = typeof Limits.Type

/** What the app can do here, as opposed to what it knows how to do. */
export const Capabilities = Schema.Struct({
  ai: Schema.Boolean,
  limits: Limits,
}).annotate({
  identifier: "Capabilities",
  description: "What the app can do here, as opposed to what it knows how to do.",
})

export type Capabilities = typeof Capabilities.Type

/** A question, and what was on screen when it was asked. */
export const ChatRequest = Schema.Struct({
  message: Schema.String.check(Schema.isMinLength(1)),
  on_screen: Schema.optionalKey(Schema.Array(Subject).check(Schema.isMaxLength(8))),
}).annotate({ identifier: "ChatRequest", description: "A question, and what was on screen when it was asked." })

export type ChatRequest = typeof ChatRequest.Type

/** One registry entry as the picker sees it: who it is, what it can do, and whether it can be opened. */
export const Competition = Schema.Struct({
  key: Schema.String,
  sport: Schema.String,
  competition: Schema.String,
  platform: Schema.String,
  label: Schema.String,
  name: Schema.String,
  week_word: Schema.String,
  judges_wire: Schema.Boolean,
  plans_weeks: Schema.Boolean,
  plans_moves: Schema.Boolean,
  browses_weeks: Schema.Boolean,
  browses_days: Schema.Boolean,
  draws_grid: Schema.Boolean,
  finds_trades: Schema.Boolean,
  evaluates_offers: Schema.Boolean,
  counters_offers: Schema.Boolean,
  shops_players: Schema.Boolean,
  logs_trades: Schema.Boolean,
  forecasts: Schema.Boolean,
  grades_calls: Schema.Boolean,
  reads_luck: Schema.Boolean,
  reads_race: Schema.Boolean,
  reads_needs: Schema.Boolean,
  profiles_managers: Schema.Boolean,
  searches_players: Schema.Boolean,
  reads_trends: Schema.Boolean,
  refreshes: Schema.Boolean,
  dates_reads: Schema.Boolean,
  syncs: Schema.Boolean,
  one_squad: Schema.Boolean,
  configured: Schema.Boolean,
  requires: Schema.String,
  blocked: Schema.NullOr(ErrorBody),
}).annotate({
  identifier: "Competition",
  description: "One registry entry as the picker sees it: who it is, what it can do, and whether it can be opened.",
})

export type Competition = typeof Competition.Type

/** A league, or a whole competition, the inbox could not read, reported as any failure is. */
export const InboxFailure = Schema.Struct({
  key: Schema.String,
  league_id: Schema.String.annotate({ description: "Empty where the competition's leagues could not be listed." }),
  league: Schema.String,
  error: ErrorBody,
}).annotate({
  identifier: "InboxFailure",
  description: "A league, or a whole competition, the inbox could not read, reported as any failure is.",
})

export type InboxFailure = typeof InboxFailure.Type

/** Every league's items due this week, soonest lock first, where you stand in each, and what could not be read. */
export const Inbox = Schema.Struct({
  items: Schema.Array(InboxItem),
  leagues: Schema.Array(LeagueStatus),
  failures: Schema.Array(InboxFailure),
}).annotate({
  identifier: "Inbox",
  description:
    "Every league's items due this week, soonest lock first, where you stand in each, and what could not be read.",
})

export type Inbox = typeof Inbox.Type

/** The free agents on screen to judge, best first. */
export const JudgeRequest = Schema.Struct({
  player_ids: Schema.Array(Schema.String).check(Schema.isMinLength(1), Schema.isMaxLength(10)),
}).annotate({ identifier: "JudgeRequest", description: "The free agents on screen to judge, best first." })

export type JudgeRequest = typeof JudgeRequest.Type

/** Where a platform's login handshake has got to. */
export const LoginState = Schema.Struct({
  status: Schema.Literals(["idle", "running", "ok", "failed"]),
  detail: Schema.String,
}).annotate({ identifier: "LoginState", description: "Where a platform's login handshake has got to." })

export type LoginState = typeof LoginState.Type

/** What a refresh dropped. */
export const Refreshed = Schema.Struct({
  dropped: Schema.Int.annotate({
    description: "How many kept platform reads went, to be asked for again on the next page.",
  }),
}).annotate({ identifier: "Refreshed", description: "What a refresh dropped." })

export type Refreshed = typeof Refreshed.Type

/** One configurable value, described without ever carrying a secret. */
export const Setting = Schema.Struct({
  key: Schema.String,
  field: Schema.String,
  secret: Schema.Boolean,
  present: Schema.Boolean,
  kind: Schema.Literals(["text", "boolean", "integer", "number", "choice"]),
  choices: Schema.Array(Schema.String),
  value: Schema.String,
  shadowed: Schema.Boolean,
  effective: Schema.String,
  mode: Schema.String,
  hint: Schema.String,
  unlocks: Schema.String,
}).annotate({ identifier: "Setting", description: "One configurable value, described without ever carrying a secret." })

export type Setting = typeof Setting.Type

/** The settings that unlock one thing, and what to know before setting them. */
export const SettingsGroup = Schema.Struct({
  title: Schema.String,
  note: Schema.String,
  section: Schema.Literals(["platforms", "ai", "advanced"]),
  platform: Schema.String,
  syncs: Schema.Boolean,
  switch: Schema.String,
  modes: Schema.Record(Schema.String, Schema.String),
  writable: Schema.Boolean,
  settings: Schema.Array(Setting),
}).annotate({
  identifier: "SettingsGroup",
  description: "The settings that unlock one thing, and what to know before setting them.",
})

export type SettingsGroup = typeof SettingsGroup.Type

/** !!! abstract "Usage Documentation"     [Models](../concepts/models.md) */
export const SettingsUpdate = Schema.Struct({
  values: Schema.Record(Schema.String, Schema.String),
}).annotate({
  identifier: "SettingsUpdate",
  description:
    "!!! abstract \"Usage Documentation\"\n    [Models](../concepts/models.md)\n\nA base class for creating Pydantic models.\n\nAttributes:\n    __class_vars__: The names of the class variables defined on the model.\n    __private_attributes__: Metadata about the private attributes of the model.\n    __signature__: The synthesized `__init__` [`Signature`][inspect.Signature] of the model.\n\n    __pydantic_complete__: Whether model building is completed, or if there are still undefined fields.\n    __pydantic_core_schema__: The core schema of the model.\n    __pydantic_custom_init__: Whether the model has a custom `__init__` function.\n    __pydantic_decorators__: Metadata containing the decorators defined on the model.\n        This replaces `Model.__validators__` and `Model.__root_validators__` from Pydantic V1.\n    __pydantic_generic_metadata__: A dictionary containing metadata about generic Pydantic models.\n        The `origin` and `args` items map to the [`__origin__`][genericalias.__origin__]\n        and [`__args__`][genericalias.__args__] attributes of [generic aliases][types-genericalias],\n        and the `parameter` item maps to the `__parameter__` attribute of generic classes.\n    __pydantic_parent_namespace__: Parent namespace of the model, used for automatic rebuilding of models.\n    __pydantic_post_init__: The name of the post-init method for the model, if defined.\n    __pydantic_root_model__: Whether the model is a [`RootModel`][pydantic.root_model.RootModel].\n    __pydantic_serializer__: The `pydantic-core` `SchemaSerializer` used to dump instances of the model.\n    __pydantic_validator__: The `pydantic-core` `SchemaValidator` used to validate instances of the model.\n\n    __pydantic_fields__: A dictionary of field names and their corresponding [`FieldInfo`][pydantic.fields.FieldInfo] objects.\n    __pydantic_computed_fields__: A dictionary of computed field names and their corresponding [`ComputedFieldInfo`][pydantic.fields.ComputedFieldInfo] objects.\n\n    __pydantic_extra__: A dictionary containing extra values, if [`extra`][pydantic.config.ConfigDict.extra]\n        is set to `'allow'`.\n    __pydantic_fields_set__: The names of fields explicitly set during instantiation.\n    __pydantic_private__: Values of private attributes set on the model instance.",
})

export type SettingsUpdate = typeof SettingsUpdate.Type

/** A sync a person asked for: under way, finished, or failed. `idle` before the first. */
export const SyncRun = Schema.Struct({
  status: Schema.Literals(["idle", "running", "done", "failed"]),
  league: Schema.String.annotate({ description: "The league it brings up to date; empty for every one." }),
  stored: Schema.Int.annotate({ description: "How many reads it stored, once done." }),
  started_at: Schema.NullOr(Instant),
  finished_at: Schema.NullOr(Instant),
  detail: Schema.String.annotate({ description: "Why it failed, in words; empty otherwise." }),
}).annotate({
  identifier: "SyncRun",
  description: "A sync a person asked for: under way, finished, or failed. `idle` before the first.",
})

export type SyncRun = typeof SyncRun.Type

/** A conversation opened on the server; asked through its turns. */
export const Thread = Schema.Struct({
  chat_id: Schema.String,
}).annotate({ identifier: "Thread", description: "A conversation opened on the server; asked through its turns." })

export type Thread = typeof Thread.Type

/** One thing said: by the person, or by the model. */
export const Turn = Schema.Struct({
  role: Schema.Literals(["you", "model"]),
  text: Schema.String,
}).annotate({ identifier: "Turn", description: "One thing said: by the person, or by the model." })

export type Turn = typeof Turn.Type
