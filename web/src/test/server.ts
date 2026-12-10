/**
 * The app's server, as a test answers for it: requests leave through the
 * real `fetch` and are answered by MSW handlers a test installs with `use`.
 *
 * A request no handler answers fails the test rather than reaching the
 * network or quietly returning nothing, and each test's handlers are dropped
 * after it, so one test's server never answers another's. Only the league
 * switcher's list is answered for every test (`shared`).
 *
 * Failing it takes more than MSW's "error" strategy: that errors the request,
 * which the app reads as a failed query and renders, so the test passes with
 * an error logged. Each one is noted here and the test fails when it ends,
 * naming every request nobody answered.
 *
 * Handlers are made with `http` from here rather than from MSW: each JSON
 * answer is completed to its endpoint's schema (`test/contract.ts`), so a test
 * names only the fields it is about.
 */
import { afterAll, afterEach, beforeAll } from "vitest";
import { http as msw, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { Schema } from "effect";
import { completed } from "@/test/contract";

type Resolver = Parameters<typeof msw.get>[1];

/** `resolver`, its JSON answer completed to what the endpoint the request reaches answers. */
function completing(resolver: Resolver): Resolver {
  return async (info) => {
    const answer = await resolver(info);

    if (!(answer instanceof Response) || !answer.ok || !answer.headers.get("content-type")?.includes("json")) return answer;

    const body = Schema.decodeUnknownSync(Schema.Json)(await answer.json());

    const { body: whole, status } = completed(info.request.method, info.request.url, body);

    return HttpResponse.json(whole, { status });
  };
}

/** MSW's handlers, each answer completed to the contract. */
export const http = {
  get: (path: string, resolver: Resolver) => msw.get(path, completing(resolver)),
  post: (path: string, resolver: Resolver) => msw.post(path, completing(resolver)),
  put: (path: string, resolver: Resolver) => msw.put(path, completing(resolver)),
  patch: (path: string, resolver: Resolver) => msw.patch(path, completing(resolver)),
  delete: (path: string, resolver: Resolver) => msw.delete(path, completing(resolver)),
  all: (path: string, resolver: Resolver) => msw.all(path, completing(resolver)),
};

/**
 * Answered for every test unless it answers otherwise: the header's league
 * switcher, on every league's page, lists the competitions. A test that needs
 * them names them with `use`, which takes precedence.
 */
const shared = [http.get("*/api/competitions", () => HttpResponse.json([]))];

export const server = setupServer(...shared);

/** The requests no handler answered since the last test ended: "GET /api/competitions". */
const unanswered: string[] = [];

server.events.on("request:unhandled", ({ request }) => {
  unanswered.push(`${request.method} ${new URL(request.url).pathname}`);
});

/**
 * The contract's client, loaded before any test: the app imports it on its first
 * call (`lib/api.ts`), and in Vitest that import goes to the main process for the
 * whole contract. `TestHost.settle` gives a fetch three macrotasks and no more, so
 * each file's first test asserted on a page whose answers were still loading.
 */
beforeAll(async () => {
  await import("@/lib/client");

  server.listen({ onUnhandledFrame: "error" });
});

afterEach(() => {
  server.resetHandlers();

  const found = unanswered.splice(0);

  if (found.length > 0) throw new Error(`No handler answered: ${[...new Set(found)].join(", ")}`);
});

afterAll(() => server.close());
