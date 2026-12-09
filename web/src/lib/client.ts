/**
 * The contract's client: every endpoint of `@fo/api`, its schemas with it.
 *
 * Loaded on the first call rather than with the page (`lib/api.ts`): the
 * schemas of every answer the server gives are most of its weight, and none
 * of them is needed to draw the shell.
 */
import { Api } from "@fo/api";
import { Effect, Layer } from "effect";
import { FetchHttpClient } from "effect/http";
import { HttpApiClient } from "effect/http-api";

/**
 * The network, `fetch` looked up on each call rather than captured once: a
 * test's interceptor replaces it after this module has loaded.
 */
const Network = FetchHttpClient.layer.pipe(
  Layer.provide(Layer.succeed(FetchHttpClient.Fetch, (input, init) => globalThis.fetch(input, init))),
);

/** The client, built over the network. */
export const client = HttpApiClient.make(Api).pipe(Effect.provide(Network));
