/**
 * How much room a scrollbar takes here, as `--scrollbar` on the root.
 *
 * Where scrollbars take room (Windows, Linux, macOS set to always show them)
 * the page column keeps its scrollbar's room whether a page is long enough to
 * need one (`scrollbar-gutter: stable`), so a short page and a long one start
 * and end at the same edges. The rail gives that room back, `13rem` less this,
 * so the page column is as wide as where scrollbars overlay (macOS, phones),
 * which is 0 here: a 1280px roster keeps every pixel it was laid out for.
 */
export function measureScrollbar(doc: Document = document): void {
  // Laid out as `main` is, a column that keeps its scrollbar's room: what it keeps is
  // what the rail gives back. (`overflow: scroll` alone reads 0 where scrollbars are
  // hidden but a styled one still takes room.)
  const probe = doc.createElement("div");

  probe.style.cssText = "position:absolute;top:-200px;width:100px;height:100px;overflow-y:auto;scrollbar-gutter:stable;visibility:hidden";

  doc.body.append(probe);

  doc.documentElement.style.setProperty("--scrollbar", `${probe.offsetWidth - probe.clientWidth}px`);

  probe.remove();
}
