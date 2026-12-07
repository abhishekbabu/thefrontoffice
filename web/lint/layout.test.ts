import { RuleTester } from "oxlint/plugins-dev";
import { noClippedTable, noTruncatedChip } from "./layout";

const tester = new RuleTester({ languageOptions: { sourceType: "module" } });

tester.run("no-truncated-chip", noTruncatedChip, {
  valid: [
    { code: 'Badge(h, { variant: "warn", class: "px-1.5" }).children("Q");' },
    // Truncating text that is not a chip is the point of `truncate`.
    { code: 'h.span.class("block truncate").children(name);' },
    { code: "Badge(h, { variant, class: extra });" },
  ],
  invalid: [
    { code: 'Badge(h, { variant: "info", class: "block max-w-full truncate px-1.5" }).children("New starter");', errors: 1 },
    { code: "Badge(h, { class: `line-clamp-1 ${x}` });", errors: 1 },
  ],
});

tester.run("no-clipped-table", noClippedTable, {
  valid: [
    { code: 'h.div.class("rounded-lg border").children(DataTable(h, { rows }));' },
    // A clip around something that is no table.
    { code: 'h.div.class("overflow-hidden").children(Chart(h));' },
  ],
  invalid: [
    { code: 'h.div.class("rounded-lg overflow-hidden").children(DataTable(h, { rows }));', errors: 1 },
    { code: 'h.div.attrs({ class: "overflow-x-hidden" }).children(Table(h));', errors: 1 },
    { code: 'h.div.attr("class", "overflow-clip").key("t").children(RosterTable(h, props));', errors: 1 },
  ],
});
