import { RuleTester } from "oxlint/plugins-dev";
import { noIdentityBranch, noNativeSelect, noNativeTitle, semanticColor } from "./front-office";

const tester = new RuleTester({ languageOptions: { sourceType: "module" } });

tester.run("semantic-color", semanticColor, {
  valid: [
    { code: 'const a = "bg-card text-muted-foreground";' },
    // A palette name that is not a utility is a word, not a color.
    { code: 'const a = "the red zone";' },
  ],
  invalid: [
    { code: 'const a = "text-red-500";', errors: 1 },
    { code: "const a = `p-2 ${b} bg-emerald-50`;", errors: 1 },
  ],
});

tester.run("no-native-title", noNativeTitle, {
  valid: [
    // A component's own `title`, and a heading's, are no attribute.
    { code: 'Empty(h, { title: "Nothing to do" });' },
    { code: 'SlideOverHeader(h, { title: "Trade", onClose });' },
    { code: 'h.span.attr("aria-label", "x");' },
    { code: 'h.span.attrs({ "aria-label": "x", class: "y" });' },
    // A key held in a variable is not known to be `title`.
    { code: "h.span.attrs({ [name]: value });" },
    { code: "h.span.attr(`data-${name}`, value);" },
  ],
  invalid: [
    { code: 'h.span.attr("title", "Projected points").children("12.3");', errors: 1 },
    { code: 'h.span.attr(`title`, "Projected points");', errors: 1 },
    { code: 'h.span.attrs({ title: "Projected points", class: "x" });', errors: 1 },
    { code: 'h.span.attrs({ "title": hint });', errors: 1 },
    { code: "h.button.attrs({ title });", errors: 1 },
  ],
});

tester.run("no-identity-branch", noIdentityBranch, {
  valid: [
    // Branching on a field the server fills is the point.
    { code: "if (group.syncs) show();" },
    // A literal that is only data is no branch.
    { code: 'const route = { platform: "yahoo" };' },
    // A word that merely contains one is not one.
    { code: 'if (kind === "nba-ish") show();' },
    { code: '["nba", "nfl"].map(label);' },
    // A constant holding a word that is not one, or holding one only as data.
    { code: 'const MODE = "daily"; if (mode === MODE) show();' },
    { code: 'const NBA = "nba"; const route = { competition: NBA };' },
    // A binding inside a function is no module-level constant.
    { code: 'function f(x) { const k = "nba"; return x === k; }' },
    { code: 'if (name.startsWith("Jo")) show();' },
  ],
  invalid: [
    { code: 'if (group.platform === "yahoo") show();', errors: 1 },
    { code: 'const daily = "NBA" !== entry.competition;', errors: 1 },
    { code: 'switch (sport) { case "basketball": break; }', errors: 1 },
    { code: 'if (["nfl", "premier-league"].includes(key)) show();', errors: 2 },
    // A module-level constant holding one is the same branch.
    { code: 'const NBA = "nba"; if (key === NBA) show();', errors: 1 },
    { code: 'export const SPORT = "soccer"; switch (s) { case SPORT: break; }', errors: 1 },
    { code: 'const FPL = "fpl"; if ([FPL, "x"].includes(p)) show();', errors: 1 },
    // A prefix, a suffix or a substring test.
    { code: 'if (key.startsWith("nba")) show();', errors: 1 },
    { code: 'const ESPN = "espn"; if (source.endsWith(ESPN)) show();', errors: 1 },
    { code: 'if (platform.includes("yahoo")) show();', errors: 1 },
    // `in` against one.
    { code: 'if ("sleeper" in links) show();', errors: 1 },
  ],
});

tester.run("no-native-select", noNativeSelect, {
  valid: [
    { code: 'Select(h, { label: "Team", value, choices, onPick });' },
    { code: "h.option.attrs({ value });" },
    // A key read by its string is data, not a builder.
    { code: 'const b = a["select"];' },
  ],
  invalid: [
    { code: 'h.select.attrs({ "aria-label": "Team" });', errors: 1 },
    { code: "html.select.children(options);", errors: 1 },
  ],
});
