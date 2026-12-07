/**
 * The front end's layout rules: what the shared components promise about
 * overflow and clipping, held where a page could still break it by hand.
 * A plugin of its own (`layout/…` in `.oxlintrc.json`), loaded as
 * `front-office.ts` is.
 */
import type { Rule } from "./front-office";

/** Anything that may hold class text: a literal, a template, or something computed. */
type Textish = { type: string; value?: unknown; quasis?: readonly { value: { raw: string } }[] };

/** The class text a literal or a template's fixed parts hold; null for anything computed. */
function classText(node: Textish | null | undefined): string | null {
  if (!node) return null;

  if (node.type === "Literal") return String(node.value);

  if (node.type === "TemplateLiteral" && node.quasis) return node.quasis.map((quasi) => quasi.value.raw).join(" ");

  return null;
}

/**
 * A chip is never cut (`components/ui/badge.ts`): it sizes to its words, and
 * where room is short it says less. `truncate` on one ended a status mid-word
 * ("Questio") and a role at a letter. Caught on a `Badge(h, { class })`.
 */
export const noTruncatedChip: Rule = {
  meta: { type: "problem", docs: { description: "A Badge is never truncated: give it a short form instead." } },
  create(context) {
    return {
      CallExpression(call) {
        if (call.callee.type !== "Identifier" || call.callee.name !== "Badge") return;

        const options = call.arguments[1];

        if (options?.type !== "ObjectExpression") return;

        for (const property of options.properties) {
          if (property.type !== "Property" || property.key.type !== "Identifier" || property.key.name !== "class") continue;

          if (/\b(truncate|text-ellipsis|line-clamp-\d)\b/.test(classText(property.value) ?? ""))
            context.report({
              node: property,
              message: "A chip is never cut: drop `truncate` and give it a short form (a word, a count) where room is short.",
            });
        }
      },
    };
  },
};

/** The tables that fit themselves: what an `overflow-hidden` around them would cut instead. */
const TABLES = new Set(["DataTable", "RosterTable", "Table"]);

const CLIPS = /\b(overflow-hidden|overflow-x-hidden|overflow-clip)\b/;

/**
 * A table fits or scrolls inside its own scroller (`components/ui/table.ts`):
 * an `overflow-hidden` wrapped around one cuts off its pinned column's shadow,
 * a chip's focus ring and the end of a row, and hides that it scrolls at all.
 * Caught on `h.div.class("… overflow-hidden …").children(DataTable(…))`, and
 * the same through `.attr("class", …)` or `.attrs({ class })`.
 */
export const noClippedTable: Rule = {
  meta: { type: "problem", docs: { description: "Never wrap a table in overflow-hidden: it scrolls inside its own scroller." } },
  create(context) {
    return {
      CallExpression(call) {
        if (call.callee.type !== "MemberExpression" || call.callee.property.type !== "Identifier" || call.callee.property.name !== "children") return;

        const wraps = call.arguments.some((argument) => argument.type === "CallExpression" && argument.callee.type === "Identifier" && TABLES.has(argument.callee.name));

        if (!wraps) return;

        // The class texts set along the builder chain the table is a child of: `h.div.class(a).attrs({ class: b })`.
        const found: string[] = [];

        for (let at = call.callee.object; ; ) {
          if (at.type === "MemberExpression") {
            at = at.object;

            continue;
          }

          if (at.type !== "CallExpression" || at.callee.type !== "MemberExpression" || at.callee.property.type !== "Identifier") break;

          const method = at.callee.property.name;
          const [first, second] = at.arguments;

          if (method === "class") found.push(classText(first) ?? "");

          if (method === "attr" && classText(first) === "class") found.push(classText(second) ?? "");

          if (method === "attrs" && first?.type === "ObjectExpression")
            for (const property of first.properties)
              if (property.type === "Property" && property.key.type === "Identifier" && property.key.name === "class") found.push(classText(property.value) ?? "");

          at = at.callee.object;
        }

        if (found.some((text) => CLIPS.test(text)))
          context.report({
            node: call,
            message: "A table scrolls inside its own scroller and fits itself: an overflow-hidden around it cuts what it draws.",
          });
      },
    };
  },
};

export default {
  meta: { name: "layout" },
  rules: { "no-truncated-chip": noTruncatedChip, "no-clipped-table": noClippedTable },
};
