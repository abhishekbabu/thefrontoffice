/**
 * The browser entry: mounts the app on the page with the platform's Layers —
 * the browser Router over the address bar, and every query's fetch.
 */
import { Router } from "@effect/ui";
import { BrowserHost, BrowserRouter } from "@effect/ui/html";
import { Effect, Layer } from "effect";
import { App } from "@/App";
import { readCompared } from "@/lib/compare";
import { QueriesLayer } from "@/lib/queries/layer";
import { AppRoute, parse, type Route } from "@/lib/route";
import { measureScrollbar } from "@/lib/motion/scrollbar";
import { currentTheme } from "@/lib/theme";
import { Landing, PANELS, SettingsPanel } from "@/pages";
import { assertPalettesResolve, paintThemeColor } from "@/themes/paint";
import "@/index.css";

assertPalettesResolve();

// Before the first render, so the rail is drawn at its width once; again on a
// resize, which is also what a change of zoom sends.
measureScrollbar();

addEventListener("resize", () => measureScrollbar());

/**
 * Start loading the page an address opens on, alongside the app's first requests.
 *
 * Left to the first render, a page's chunk is asked for only once the
 * competitions and then its leagues have answered, and its own data only once
 * the chunk has: three round trips one after another before the page can ask
 * for anything.
 */
function preload(route: Route): Promise<void> {
  if (route.page === "settings") return SettingsPanel.preload();

  if (route.page === "landing") return Landing.preload();

  return PANELS[route.view].preload();
}

void preload(parse(location.pathname));

/**
 * Every other page, once the browser is idle after the first: a tab opened
 * before its chunk has arrived shows a placeholder in place of the page's
 * header for a frame, and the header dropping out and back is the jump a
 * change of tab must not make. After the first paint, so it costs that nothing.
 */
addEventListener("load", () => {
  const later = (run: () => void) => ("requestIdleCallback" in window ? requestIdleCallback(run) : setTimeout(run, 1));

  // Said on the page once every one is ready to draw at once, for the browser suite to wait on.
  const ready = () => (document.documentElement.dataset.pagesReady = "");

  later(() => void Promise.all(Object.values(PANELS).map((panel) => panel.preload())).then(ready, console.warn));
});

// The browser's chrome in the mode and palette painted, where they differ from the system's.
paintThemeColor();

// Only a production build has a worker to register (`src/sw/worker.ts`). One
// that will not register leaves the app as it was, a page that needs the network.
if (import.meta.env.PROD && "serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js").catch(console.warn);

const { mode, followsSystem } = currentTheme();

const props = Router.props(AppRoute).pipe(
  Effect.map(({ route }) => ({ route, mode, followsSystem, compared: readCompared() })),
);

const Main = BrowserHost.mount(App, props, document.getElementById("root")!).pipe(
  Layer.provide(Layer.mergeAll(BrowserRouter.layer({ routes: AppRoute }), QueriesLayer)),
);

Layer.launch(Main).pipe(Effect.runFork);
