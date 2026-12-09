import { Effect, Layer } from "effect"
import { FetchHttpClient, HttpClient } from "effect/http"

/**
 * The network, played by a `fetch` that records each URL asked for and
 * answers with `answer`, so no test opens a socket. `answer` is called once
 * per request, so it may answer each attempt differently.
 */
export const network = (answer: (url: string, attempt: number) => Response | Promise<Response>) => {
  const asked: Array<string> = []
  const fetch = async (input: string | URL | Request) => {
    const url = new Request(input).url
    asked.push(url)
    return answer(url, asked.length)
  }
  const layer = FetchHttpClient.layer.pipe(Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)))
  return { asked, layer }
}

/** A network where nothing answers. */
export const refused = () => {
  throw new TypeError("Unable to connect")
}

/** The error a GET of `url` fails with over a network answering `answer`. */
export const failureOf = (answer: () => Response | Promise<Response>) =>
  Effect.gen(function* () {
    const http = HttpClient.filterStatusOk(yield* HttpClient.HttpClient)
    return yield* Effect.flip(http.get("https://platform.test/x"))
  }).pipe(Effect.provide(network(answer).layer))
