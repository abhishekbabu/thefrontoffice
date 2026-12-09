import { Schema } from "effect"

/**
 * What the app keeps on this machine for itself and never shows as such: the
 * models the stores in `@fo/storage` read back. Each decodes exactly what the
 * Python app's `model_dump(mode="json")` wrote, so both servers read one
 * store; instants stay the ISO text Python wrote (aware UTC, `+00:00`), as in
 * the rest of the contract.
 */

/**
 * A model's answer, kept with a digest of exactly what it was given:
 * `Remembered[AnswerT]` in `domain/models/answers.py`. Asked again only when
 * that digest changes.
 */
export const Remembered = <S extends Schema.Top>(answer: S) =>
  Schema.Struct({
    answer,
    inputs: Schema.String.annotate({ description: "A digest of what the answer was given; a fresh ask compares against it." }),
    answered_at: Schema.String,
  })

/**
 * What the manager decided about one to-do item: dismissed against the
 * fingerprint it had, so an item that changes comes back; or snoozed until an
 * aware UTC instant. `ItemState` in `domain/models/week.py`.
 */
export const ItemState = Schema.Struct({
  key: Schema.String,
  dismissed_as: Schema.optionalKey(Schema.String).annotate({
    description: "The fingerprint the item had when dismissed; empty if not.",
  }),
  snoozed_until: Schema.optionalKey(Schema.NullOr(Schema.String)).annotate({
    description: "Hidden until then, aware UTC; None if not.",
  }),
})
export type ItemState = typeof ItemState.Type

/** Which way a player's price is called: `MarketCall` in `domain/models/trade_value.py`. */
export const MarketCall = Schema.Literals(["sell_high", "hold", "buy_low"])
export type MarketCall = typeof MarketCall.Type

/**
 * A call on a player's price as first made, kept so his figure weeks later
 * can be read against it: `KeptMarketCall` in `domain/models/accuracy.py`.
 */
export const KeptMarketCall = Schema.Struct({
  player_id: Schema.String,
  player: Schema.String,
  call: MarketCall,
  then: Schema.Number.annotate({ description: "What he gave a game over his last few games when it was called." }),
  measure: Schema.String.annotate({ description: "What the figures count, a game: 'pts', 'value'." }),
  at: Schema.String.annotate({ description: "When it was first called, aware UTC." }),
  later: Schema.optionalKey(Schema.NullOr(Schema.Number)).annotate({
    description: "The same figure `MARKET_WAIT` or more after; None until it is read.",
  }),
})
export type KeptMarketCall = typeof KeptMarketCall.Type
