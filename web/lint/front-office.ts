/**
 * The front end's own lint rules: what neither `tsc`, Oxlint's built-in rules
 * nor the production build can see, each here because something went wrong.
 *
 * Loaded by Oxlint from `.oxlintrc.json`, as TypeScript that Node runs with
 * its types stripped, so only erasable syntax belongs here.
 */
import type { RuleTester } from "oxlint/plugins-dev";

/** A rule as Oxlint takes one; the package names the type only through its tester. */
export type Rule = Parameters<RuleTester["run"]>[1];

/** Tailwind's own palette, which a theme cannot follow. */
const PALETTE =
  "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|" +
  "teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";

const RAW_COLOR = new RegExp(`\\b(text|bg|border|ring|fill|stroke|from|via|to)-(${PALETTE})-[0-9]{2,3}\\b`);

/**
 * Color comes only from semantic tokens. A raw palette utility (`text-red-500`)
 * cannot follow a palette change, and bypasses the light-dark pair every
 * token is.
 */
export const semanticColor: Rule = {
  meta: { type: "problem", docs: { description: "Color comes from semantic tokens, never Tailwind's palette." } },
  create(context) {
    const check = (node: NonNullable<Parameters<typeof context.report>[0]["node"]>, text: string) => {
      const found = RAW_COLOR.exec(text);

      if (found)
        context.report({
          node,
          message: `\`${found[0]}\`: color comes from semantic tokens (bg-card, text-muted-foreground), which follow a palette change.`,
        });
    };

    return {
      Literal: (node) => check(node, String(node.value)),
      TemplateElement: (node) => check(node, node.value.raw),
    };
  },
};

/**
 * Tooltips go through `IconButton`, `Hint`, `ExternalLink` or `Tip`
 * (components/ui/overlays/tooltip.ts). A native one cannot be styled, waits a
 * second before appearing, and never shows on keyboard focus, so a control
 * whose only label is a `title` has no label at all for anyone not using a
 * mouse.
 *
 * An element's attributes are set on its builder: `.attr("title", …)` and
 * `.attrs({ title: … })`, so those are what this catches. A `title` anywhere
 * else is no attribute — `Empty(h, { title })` is a heading, and a
 * component's `title` prop is its own — and is left alone.
 *
 * That an `IconButton` carries its `label` needs no rule: the label is a
 * required field of its props Schema, so leaving it out fails the type check.
 */
export const noNativeTitle: Rule = {
  meta: { type: "problem", docs: { description: "Use a tooltip component, not a native title attribute." } },
  create(context) {
    const message = "Use IconButton, Hint or Tip: a native title is invisible to keyboard focus and cannot be styled.";

    return {
      CallExpression(call) {
        const { callee } = call;

        if (callee.type !== "MemberExpression" || callee.computed || callee.property.type !== "Identifier") return;

        const [first] = call.arguments;

        if (first === undefined) return;

        // `"title"`, or `` `title` `` with nothing interpolated.
        const titled =
          (first.type === "Literal" && first.value === "title") ||
          (first.type === "TemplateLiteral" && first.expressions.length === 0 && first.quasis[0]?.value.cooked === "title");

        if (callee.property.name === "attr" && titled) context.report({ node: first, message });

        if (callee.property.name === "attrs" && first.type === "ObjectExpression")
          for (const property of first.properties) {
            if (property.type !== "Property") continue;

            // `{ title }`, `{ "title": … }`; a computed key is not known to be one.
            const { key } = property;
            const named = key.type === "Identifier" ? !property.computed && key.name === "title" : false;

            if (named || (key.type === "Literal" && key.value === "title")) context.report({ node: property, message });
          }
      },
    };
  },
};

/** Competitions, sports and platforms, which a panel never branches on. */
const IDENTITIES = new Set([
  "nba",
  "nfl",
  "premier-league",
  "premier_league",
  "basketball",
  "football",
  "soccer",
  "yahoo",
  "sleeper",
  "espn",
  "fpl",
]);

/** Whether `node` is a string literal naming one; a type guard, since an ESTree literal may be any primitive. */
function namesIdentity(node: { type: string; value?: unknown }): node is { type: "Literal"; value: string } {
  return node.type === "Literal" && typeof node.value === "string" && IDENTITIES.has(node.value.toLowerCase());
}

/** Whether `node` is an identifier bound to one of `constants`. */
function namesConstant(
  node: { type: string; name?: unknown },
  constants: ReadonlySet<string>,
): node is { type: "Identifier"; name: string } {
  return node.type === "Identifier" && typeof node.name === "string" && constants.has(node.name);
}

/** String tests that branch as surely as `===` does: `key.startsWith("nba")`, `name.includes("yahoo")`. */
const AFFIXES = new Set(["startsWith", "endsWith", "includes"]);

/**
 * A panel or component never branches on which competition, sport or
 * platform it shows: it branches on whether a field is there. `if (sport ===
 * "basketball")` is a feature only one competition gets, decided where every
 * competition is drawn; the server leaves a field out where a competition
 * cannot fill it, and the panel shows less.
 *
 * An identity is a literal naming one, or a module-level `const` holding such
 * a literal (`const NBA = "nba"`). Catches `===`/`!==`/`==`/`!=` and `in`
 * against one, a `case` of one, `[…].includes(x)` over a list holding one, and
 * `.startsWith`/`.endsWith`/`.includes` of one. A literal that is only data —
 * a route segment, a label — is not a branch and is left alone. A constant
 * imported from another file is not seen: a lint rule reads one file.
 */
export const noIdentityBranch: Rule = {
  meta: {
    type: "problem",
    docs: { description: "Branch on a field being present, never on a competition, sport or platform name." },
  },
  create(context) {
    const message =
      "Branch on a field the server fills, never on a competition, sport or platform name: another competition would need this line changed.";

    const constants = new Set<string>();

    const isIdentity = (node: { type: string; value?: unknown; name?: unknown }) =>
      namesIdentity(node) || namesConstant(node, constants);

    return {
      Program(program) {
        for (const statement of program.body) {
          const declaration = statement.type === "ExportNamedDeclaration" ? statement.declaration : statement;

          if (declaration?.type !== "VariableDeclaration" || declaration.kind !== "const") continue;

          for (const { id, init } of declaration.declarations)
            if (id.type === "Identifier" && init && namesIdentity(init)) constants.add(id.name);
        }
      },
      BinaryExpression(node) {
        if (!["===", "!==", "==", "!=", "in"].includes(node.operator)) return;

        for (const side of [node.left, node.right]) if (isIdentity(side)) context.report({ node: side, message });
      },
      SwitchCase(node) {
        if (node.test && isIdentity(node.test)) context.report({ node: node.test, message });
      },
      CallExpression(call) {
        const { callee } = call;

        if (callee.type !== "MemberExpression" || callee.computed || callee.property.type !== "Identifier") return;

        if (!AFFIXES.has(callee.property.name)) return;

        for (const argument of call.arguments) if (isIdentity(argument)) context.report({ node: argument, message });

        if (callee.property.name !== "includes" || callee.object.type !== "ArrayExpression") return;

        for (const element of callee.object.elements)
          if (element && isIdentity(element)) context.report({ node: element, message });
      },
    };
  },
};

/**
 * Every list to pick one from is `Select` (components/ui/controls/select.ts).
 * Four were styled where they stood and drifted: the browser's arrow against
 * the border, a different padding, width and weight in each.
 *
 * An element is made from its builder, `h.select`, so that is what this
 * catches; `Select` itself is the one file allowed it (`.oxlintrc.json`).
 */
export const noNativeSelect: Rule = {
  meta: { type: "problem", docs: { description: "Use the Select control, not a raw <select>." } },
  create(context) {
    return {
      MemberExpression(node) {
        if (!node.computed && node.property.type === "Identifier" && node.property.name === "select")
          context.report({
            node: node.property,
            message: "Use Select (components/ui/controls/select.ts): one arrow, padding and tap target for every list.",
          });
      },
    };
  },
};

export default {
  meta: { name: "front-office" },
  rules: {
    "semantic-color": semanticColor,
    "no-native-title": noNativeTitle,
    "no-identity-branch": noIdentityBranch,
    "no-native-select": noNativeSelect,
  },
};
