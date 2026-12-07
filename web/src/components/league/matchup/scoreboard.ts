import type { Html } from "@effect/ui/html";
import { Categories } from "@/components/league/matchup/categories";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { Label, Meta } from "@/components/ui/label";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { percent, percentPoints, signed } from "@/lib/format";
import type { CategoryLine, Summary } from "@/lib/types";
import { pressableRow } from "@/lib/motion/press";
import { cn } from "@/lib/utils";

/** The week as margins, as the week's summary carries it. */
export type Contest = NonNullable<Summary["contest"]>;

export type ContestLine = Contest["lines"][number];

/**
 * One day of the week, where a lineup is set by the day: its label, its date, each category's figures on it,
 * and the week's margins as they stood entering it, where the day carries them.
 */
export type ScoreDay = { day: string; title: string; lines: Summary["categories"]; contest?: Contest | null };

type Standing = ContestLine["standing"];

/**
 * Each standing in a word, a shape and a tone: the word and the shape carry it
 * where the hue does not. Close leads, because it is the one a move can turn.
 */
const STANDINGS: Record<Standing, { word: string; mark: string; variant: "ok" | "info" | "warn"; bar: string }> = {
  close: { word: "close", mark: "◐", variant: "info", bar: "bg-accent-foreground" },
  safe: { word: "safe", mark: "●", variant: "ok", bar: "bg-ok" },
  lost: { word: "lost", mark: "○", variant: "warn", bar: "bg-warn" },
};

const ORDER: readonly Standing[] = ["close", "safe", "lost"];

/**
 * Where the week stands and what turns it, the first thing under the header:
 * in a categories week each category you–them with its chance and whether it
 * is safe, close or lost, the moves that flip a close one under it, and the
 * lost ones folded to a line; in a points week the one margin, its range and
 * the moves that raise the chance. Read off which fields the contest carries,
 * never the sport. The full table of figures is behind a line at the foot.
 *
 * With a `day`, the day's: each category's figures on it, the chances as the
 * week stood entering it, and only the moves made for it.
 */
export function Scoreboard<M>(
  h: Html.H<M>,
  {
    contest,
    day,
    table = [],
    onMove,
  }: {
    contest: Contest;
    day?: ScoreDay | undefined;
    table?: readonly CategoryLine[] | undefined;
    /** The caller's message for opening a move's comparison, by its to-do key; nothing where it opens none. */
    onMove?: ((key: string) => M | undefined) | undefined;
  },
) {
  const read = day?.contest ?? contest;
  const moves = day ? contest.moves.filter((move) => move.day === day.day) : contest.moves;
  const categories = contest.lines.length > 0;

  return Card(h).children(
    CardHeader(h).children(
      h.span(categories ? "Categories" : "Score"),
      h.span(categories ? counts(read.lines) : `${percent(read.win)} to win`),
    ),
    categories ? Lines(h, { lines: read.lines, moves, day, onMove }) : Points(h, { contest: read, moves }),
    contest.games_mine != null &&
      contest.games_theirs != null &&
      !day &&
      Meta(h, { as: "div", class: "border-t border-border px-4 py-2" }).children(
        `Games left ${contest.games_mine}–${contest.games_theirs}`,
      ),
    table.length > 0 &&
      Disclosure(h, {
        summary: [day ? `All categories · ${day.title}` : "All categories"],
        children: [h.div.class("[&>*]:rounded-none [&>*]:border-0").children(Categories(h, { lines: table, title: day ? day.title : "Week" }))],
      }),
  );
}

/** "chase 3 · safe 2 · lost 4": how many of each, close first. */
function counts(lines: readonly ContestLine[]): string {
  return ORDER.flatMap((standing) => {
    const n = lines.filter((line) => line.standing === standing).length;

    return n > 0 ? [`${standing === "close" ? "chase" : standing} ${n}`] : [];
  }).join(" · ");
}

/** A category's figures as shown: the day's where it shows one, else the score now, else its projected end. */
function figures(line: ContestLine, day: ScoreDay | undefined): string {
  if (day) {
    const on = day.lines.find((found) => found.name === line.name);

    return on && (on.mine || on.theirs) ? `${on.mine || "–"}–${on.theirs || "–"}` : "";
  }

  if (line.mine || line.theirs) return `${line.mine || "–"}–${line.theirs || "–"}`;

  return line.projected_mine && `${line.projected_mine}–${line.projected_theirs}`;
}

function Lines<M>(
  h: Html.H<M>,
  {
    lines,
    moves,
    day,
    onMove,
  }: {
    lines: readonly ContestLine[];
    moves: Contest["moves"];
    day: ScoreDay | undefined;
    onMove: ((key: string) => M | undefined) | undefined;
  },
) {
  const shown = ORDER.flatMap((standing) => lines.filter((line) => line.standing === standing && standing !== "lost"));
  const lost = lines.filter((line) => line.standing === "lost");

  return h.div.class("flex flex-col py-1").children(
    shown.map((line) => {
      const flipping = line.standing === "close" ? moves.filter((move) => move.flips.includes(line.name)) : [];

      return h.div.key(line.name).children(
        Line(h, { line, day }),
        flipping.map((move) => Flip(h, { move, open: onMove?.(move.key) }).key(`${line.name}-${move.key}`)),
      );
    }),
    // Gone whatever is done: one line, opened to see each.
    lost.length > 0 &&
      Disclosure(h, {
        summary: [`${STANDINGS.lost.mark} ${lost.map((line) => line.name).join(" · ")} lost`],
        class: "mt-1",
        children: [h.div.class("pb-1").children(lost.map((line) => Line(h, { line, day }).key(line.name)))],
      }),
  );
}

/** "Oubre for Gobert flips ST · costs BLK": a move and the margins it turns either way. */
export function flipText(move: Contest["moves"][number]): string {
  return [`${move.title} flips ${move.flips.join(", ")}`, move.costs.length > 0 && `costs ${move.costs.join(", ")}`]
    .filter(Boolean)
    .join(" · ");
}

/** A move under the close category it flips, one line, opening its comparison where the caller can. */
function Flip<M>(h: Html.H<M>, { move, open }: { move: Contest["moves"][number]; open: M | undefined }) {
  const text = `↳ ${flipText(move)}`;
  const line = "block w-full truncate pl-[4.5rem] pr-4 text-left text-[12px] text-muted-foreground";

  return open === undefined
    ? h.div.attr("class", cn(line, "pb-1")).children(text)
    : h.button
        .attrs({ type: "button", class: cn(line, "py-1 hover:text-foreground max-md:min-h-11", pressableRow) })
        .on("click", open)
        .children(text);
}

/** One category: its name, a bar of its chance, the figures, and its standing in a word and a shape. */
function Line<M>(h: Html.H<M>, { line, day }: { line: ContestLine; day: ScoreDay | undefined }) {
  const standing = STANDINGS[line.standing];
  const shown = figures(line, day);

  return h.div.class("flex min-h-9 items-center gap-3 px-4 font-mono text-[12.5px]").children(
    Label(h, { class: "w-12 shrink-0" }).children(line.name),
    h.div
      .attrs({ "aria-hidden": "true", class: "h-1.5 min-w-8 flex-1 overflow-hidden rounded-full bg-muted" })
      .children(h.div.attr("class", cn("h-full rounded-full", standing.bar)).style({ width: percent(line.win) })),
    h.span.class("w-28 shrink-0 text-right tabular-nums").children(shown || "—"),
    Badge(h, { variant: standing.variant, appearance: "pill", class: "w-24 shrink-0 justify-center" }).children(
      `${standing.mark} ${line.locked ? "locked" : standing.word} ${percent(line.win)}`,
    ),
  );
}

function Points<M>(h: Html.H<M>, { contest, moves }: { contest: Contest; moves: Contest["moves"] }) {
  const { low, median, high } = contest.margin;

  return h.div.class("flex flex-col gap-1 px-4 py-2.5 font-mono text-[12.5px]").children(
    h.div.class("flex items-baseline gap-3").children(
      Label(h).children("Margin"),
      h.span.class("text-[15px] font-semibold").children(signed(median)),
      h.span.class("text-muted-foreground").children(`${signed(low)} to ${signed(high)}`),
    ),
    moves.map((move) =>
      h.div
        .key(move.key)
        .class("flex items-baseline gap-3 text-muted-foreground")
        .children(
          h.span.class("font-sans text-[12px]").children(`↳ ${move.title}`),
          move.win_change != null && h.span.class("text-foreground").children(percentPoints(move.win_change)),
        ),
    ),
  );
}
