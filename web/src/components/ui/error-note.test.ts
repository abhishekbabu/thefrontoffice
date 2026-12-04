import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import { RemedyAction } from "@/components/ui/error-note";
import type { Remedy } from "@/lib/types";
import { page, showing } from "@/test/play";
import { server } from "@/test/server";

const RENEW: Remedy = { action: "renew", label: "Refresh from Ardia", platform: "yahoo", url: "", command: "" };
const BUTTON = HtmlLocator.role("button", { name: "Refresh from Ardia" });

/** The renew control, with each renewal the page asks for counted and answered by `answer`. */
const renewing = (answer: () => Response) =>
  Effect.gen(function* () {
    const asked: string[] = [];

    server.use(
      http.post("*/api/platforms/:platform/session/refresh", ({ params }) => {
        asked.push(String(params["platform"]));

        return answer();
      }),
    );

    const play = yield* HtmlPlay.make(showing((h) => h.div(RemedyAction(h, { key: "renew", props: { remedy: RENEW } }))), {});

    return { play, asked };
  });

it.layer(page(), { buildPerTest: true })("A renew remedy", (it) => {
  it.effect("renews the platform's session on a click", () =>
    Effect.gen(function* () {
      const { play, asked } = yield* renewing(() => HttpResponse.json({ cookies: 2, changed: true }));

      yield* play.click(BUTTON);

      assert.deepStrictEqual(asked, ["yahoo"]);
    }),
  );

  it.effect("says why, in the server's words, when the browser could not be read", () =>
    Effect.gen(function* () {
      const { play } = yield* renewing(() =>
        HttpResponse.json({ detail: "Ardia isn't running.", code: "platform_unavailable", remedy: null }, { status: 503 }),
      );

      yield* play.click(BUTTON);

      yield* play.expect(Locator.text("Ardia isn't running.")).toExist();
    }),
  );
});
