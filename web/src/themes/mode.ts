/**
 * The mode as more than one control changes it: the rail's toggle and the
 * league switcher's. A choice is announced on the document (`MODE_EVENT`), so
 * every control showing the mode hears of one made elsewhere.
 */
import { HtmlSubscription } from "@effect/ui/html";

/** The custom event a chosen mode is announced by, its `detail` the mode. */
export const MODE_EVENT = "front-office:mode";

type Mode = "light" | "dark";

const isMode = (value: unknown): value is Mode => value === "light" || value === "dark";

/** The mode the page is painted in now: what a control opened later starts from. Read inside an Effect. */
export function paintedMode(): Mode {
  return document.documentElement.classList.contains("dark") ? "dark" : "light";
}

/** A mode chosen anywhere on the page, as it is chosen. */
export function chosenMode<M>(toMessage: (mode: Mode) => M) {
  return HtmlSubscription.onCustomEvent(MODE_EVENT, ({ detail }) => (isMode(detail) ? toMessage(detail) : undefined));
}
