import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueHeader } from "@/components/league/page-header";
import { Card, CardHeader } from "@/components/ui/card";
import { Meta } from "@/components/ui/label";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { CardNote, Empty, QueryState } from "@/components/ui/state";
import { Table, Td, Th } from "@/components/ui/table";
import { ToneMark, UNMARKED } from "@/components/ui/tone-mark";
import { signed } from "@/lib/format";
import { GetAccuracy } from "@/lib/queries/moves";
import { AppRoute } from "@/lib/route";
import type { Competition, League } from "@/lib/types";
import { wire } from "@/lib/wire";
import { Projections, projectionLine } from "@/panels/accuracy/projections";
import { pooledLine, replayLine } from "@/panels/accuracy/replay";
import { DRIFT, gradeLine, range, verdict, type Call, type Calibration } from "@/panels/accuracy/read";
import { settledLine, Weeks } from "@/panels/accuracy/weeks";

/** How one call went: right, wrong, or not settled yet, each with its tone. */
const OUTCOME = {
  right: { word: "right", tone: "good" },
  wrong: { word: "wrong", tone: "warning" },
  pending: { word: "pending", tone: "neutral" },
} as const;

/**
 * How good the app's calls have been, in one league: the answer first — whether
 * its week chances came true as often as they said — then each chance bucket,
 * said beside won, then one line per kind of call made. Every call, graded,
 * sits behind an expand.
 *
 * The chances are the calls kept, and where none was kept before a week began
 * — before keeping started, or first read mid-week — the week replayed after the
 * fact where the league can rebuild it, counted and marked apart as replayed.
 */
export const AccuracyPanel = Html.component({
  name: "AccuracyPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    accuracy: {
      query: GetAccuracy,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
  },
}).make({
  init: () => null,
  update: {},
  view: (h) => {
    const { competition, league } = h.props;
    const found = Option.getOrUndefined(AsyncResult.value(h.queries.accuracy));
    const since = found?.since ? new Date(found.since).toLocaleDateString([], { day: "numeric", month: "short" }) : "";
    // A league whose weeks are not forecast leads on what it does have: the projections' miss, else a call grade.
    const unforecast = found !== undefined && found.weeks === null;
    const projected = unforecast && found.projections ? projectionLine(found.projections) : null;

    const headline =
      found === undefined
        ? null
        : found.weeks
          ? (verdict(found.weeks) ?? "Too early: no forecast week settled yet")
          : (projected ?? (found.grades[0] ? gradeLine(found.grades[0]) : "Nothing graded yet"));

    const kept = found !== undefined && (found.since !== null || (found.projections?.games ?? 0) > 0 || found.replayed !== null);

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league, tab: "accuracy" }),
      QueryState(h, h.queries.accuracy, { lines: 4 }),
      found !== undefined &&
        !kept &&
        Empty(h, { title: "Nothing kept yet", detail: "Chances and moves are kept from the next time a week is read." }),
      found !== undefined &&
        kept &&
        h.div.class("flex flex-col gap-3 p-5").children(
          Card(h).children(
            CardHeader(h).children(h.span("Accuracy"), since && h.span(`since ${since}`)),
            h.div.class("flex flex-col gap-1 px-4 py-3").children(
              h.p
                .class("font-display text-[17px] font-semibold leading-snug")
                .children(headline),
              found.weeks && Meta(h).children(settledLine(found.weeks.matchups, found.history)),
            ),
            found.weeks && found.weeks.buckets.length > 0 && Strip(h, "Win chance", found.weeks),
            Weeks(h, found.history),
            found.pooled &&
              Aside(h, "pooled", pooledLine(found.pooled, found.pooled_leagues), "Pooled by chance", found.pooled),
            found.categories && found.categories.buckets.length > 0 && Strip(h, "Category chance", found.categories),
            found.grades.length > 0 &&
              h.ul
                .class("flex flex-col border-t border-border px-4 py-2")
                .children(found.grades.map((grade) => h.li.key(grade.kind).class("py-1 text-[13px]").children(gradeLine(grade)))),
            found.calls.length > 0 &&
              Disclosure(h, { summary: [`All calls (${found.calls.length})`], children: [Calls(h, found.calls)] }),
            found.projections && Projections(h, found.projections, projected !== null),
            found.replayed &&
              Aside(h, "replayed", replayLine(found.replayed), "Replayed by chance", found.replayed, "Replayed, not as called"),
          ),
          found.calls.length === 0 && CardNote(h).children("No streamer or trade made since keeping began."),
        ),
    );
  },
});

/**
 * A calibration that is not this league's live record — every league's pooled, or the season replayed after the
 * fact — below it and never its verdict: one line, with its buckets behind an expand.
 */
function Aside<M>(h: Html.H<M>, key: string, line: string | null, summary: string, calibration: Calibration, title = summary) {
  if (!line) return null;

  return [
    h.p.key(key).class("border-t border-border px-4 py-2 text-[13px] text-muted-foreground").children(line),
    Disclosure(h, { summary: [summary], children: [Strip(h, title, calibration)] }),
  ];
}

/** One line per bucket of chances: what was said, how often it came true and of how many, and whether that is right. */
function Strip<M>(h: Html.H<M>, title: string, calibration: Calibration) {
  return h.div.class("border-t border-border px-4 py-2").children(
    Meta(h, { as: "div", class: "pb-1" }).children(title),
    h.ul.class("flex flex-col").children(
      calibration.buckets.map((bucket) => {
        const { word, tone } = DRIFT[bucket.drift];

        return h.li
          .key(`${bucket.low}`)
          .class("flex items-baseline justify-between gap-3 py-0.5 text-[13px] tabular-nums")
          .children(
            h.span.children(
              `Said ${range(bucket)} · won ${Math.round(bucket.won * 100)}% `,
              Meta(h).children(`of ${bucket.matchups}`),
            ),
            ToneMark(h, { value: word, tone, label: `${range(bucket)}: ${word}`, marks: UNMARKED }),
          );
      }),
    ),
  );
}

/** Every call graded, newest first: when, what, and how it went. */
function Calls<M>(h: Html.H<M>, calls: readonly Call[]) {
  return h.div.class("overflow-x-auto").children(
    Table(h).children(
      h.thead.children(
        h.tr.children(Th(h).children("Date"), Th(h).children("Call"), Th(h, "text-right").children("Result")),
      ),
      h.tbody.children(
        calls.map((call, i) => {
          const { word, tone } = OUTCOME[call.hit === null || call.hit === undefined ? "pending" : call.hit ? "right" : "wrong"];

          const detail =
            call.since !== null && call.since !== undefined
              ? `${signed(call.since)} ${call.measure === "value" ? "value" : "pts"}`
              : call.categories.join(", ");

          return h.tr.key(`${call.at}-${i}`).children(
            Td(h, "whitespace-nowrap").children(
              new Date(call.at).toLocaleDateString([], { day: "numeric", month: "short" }),
            ),
            Td(h, "w-full").children(call.title),
            Td(h, "whitespace-nowrap text-right").children(
              detail && Meta(h, { class: "mr-2" }).children(detail),
              ToneMark(h, { value: word, tone, label: `${call.title}: ${word}`, marks: UNMARKED }),
            ),
          );
        }),
      ),
    ),
  );
}
