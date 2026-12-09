import { Config, Context, Effect, Layer } from "effect"

/** Everything ported so far. */
export const PORTED = ["teams@premier-league-fpl"]

/**
 * Which (endpoint, competition entry) pairs this server answers itself; every
 * other request to a ported route still goes to the Python app. Ported per pair
 * rather than per route, because routes are competition-generic and providers
 * are not: FPL can be wholly here while NBA still proxies.
 */
export class PortMatrix extends Context.Service<
  PortMatrix,
  { readonly serves: (endpoint: string, key: string) => boolean }
>()("@fo/server/PortMatrix") {
  /**
   * `FO_PORTED`, as `endpoint@key` pairs separated by commas; by default every
   * pair ported so far. `none` (or any list naming no pair) sends everything to Python.
   */
  static readonly layer = Layer.effect(
    PortMatrix,
    Effect.gen(function* () {
      const listed = yield* Config.String("FO_PORTED").pipe(Config.withDefault(PORTED.join(",")))
      const pairs = new Set(listed.split(",").map((pair) => pair.trim()))
      return { serves: (endpoint, key) => pairs.has(`${endpoint}@${key}`) }
    }),
  )
}
