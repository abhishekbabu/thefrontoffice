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
 */
import { afterAll, afterEach, beforeAll } from "vitest";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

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

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));

afterEach(() => {
  server.resetHandlers();

  const found = unanswered.splice(0);

  if (found.length > 0) throw new Error(`No handler answered: ${[...new Set(found)].join(", ")}`);
});

afterAll(() => server.close());
