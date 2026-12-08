import { Config, Context, Effect, Layer } from "effect"

/** Where the Python app answers every route this server has not ported yet. */
export class Upstream extends Context.Service<Upstream, { readonly url: string }>()("@fo/server/Upstream") {
  /** `FO_PYTHON_URL`, by default the app `just ui` serves on :8000. */
  static readonly layer = Layer.effect(
    Upstream,
    Effect.gen(function* () {
      const url = yield* Config.String("FO_PYTHON_URL").pipe(Config.withDefault("http://127.0.0.1:8000"))
      return { url: url.replace(/\/+$/, "") }
    }),
  )
}
