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
import { currentTheme } from "@/lib/theme";
import { Landing, PANELS, SettingsPanel } from "@/pages";
import { assertPalettesResolve } from "@/themes/paint";
import "@/index.css";

assertPalettesResolve();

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

const { mode, followsSystem } = currentTheme();

const props = Router.props(AppRoute).pipe(
  Effect.map(({ route }) => ({ route, mode, followsSystem, compared: readCompared() })),
);

const Main = BrowserHost.mount(App, props, document.getElementById("root")!).pipe(
  Layer.provide(Layer.mergeAll(BrowserRouter.layer({ routes: AppRoute }), QueriesLayer)),
);

Layer.launch(Main).pipe(Effect.runFork);
