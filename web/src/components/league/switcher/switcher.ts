/**
 * The league switcher: the name of the league on screen, which opens every
 * league you are in, across every competition, each with where you stand in it.
 *
 * One list rather than a list of competitions above a list of leagues: with
 * five leagues in one competition, the two lists pushed what you came to look
 * at below the fold. The line beside each league is what says when to switch.
 */
import { Command, Component, Router, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Popover } from "@effect/ui-kit";
import { Effect, Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueGroup } from "@/components/league/switcher/group";
import { Icon } from "@/components/ui/icon";
import { pressable } from "@/lib/motion/press";
import { ListCompetitions } from "@/lib/queries/app";
import { GetInbox } from "@/lib/queries/inbox";
import { AppRoute, pageOf } from "@/lib/route";
import { Mode, PaintMode } from "@/lib/theme";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { DEFAULT_VIEW, VIEWS } from "@/lib/views";
import { wire } from "@/lib/wire";
import { chosenMode, paintedMode } from "@/themes/mode";

const SwitcherMessage = UiSchema.TaggedEnum({
  RequestedOpen: {},
  RequestedClose: {},
  /** Where the page is as the list opens: the page each league's link keeps, and the mode the toggle offers away from. */
  ReadPlace: { view: Schema.Literals(VIEWS), mode: Mode },
  ClickedMode: {},
  ChoseModeElsewhere: { mode: Mode },
});

/**
 * The page on screen and the mode it is painted in, read as the list opens
 * rather than handed in: every page draws the header this sits in, and none
 * of them is told which page the address names.
 */
class ReadPlace extends Command.Service<ReadPlace>()("switcher/ReadPlace", { success: SwitcherMessage }) {
  static readonly layer = this.toLayer(
    Effect.map(Router.Router, (router) => () =>
      Router.currentRoute(AppRoute).pipe(
        Effect.provideService(Router.Router, router),
        Effect.map((route) => {
          const page = pageOf(route);

          return SwitcherMessage.ReadPlace({
            view: page.page === "competition" ? page.view : DEFAULT_VIEW,
            mode: paintedMode(),
          });
        }),
      ),
    ),
  );
}

const row = cn("flex min-h-11 items-center gap-2 rounded-md px-2 text-[13px] text-muted-foreground hover:bg-muted", pressable);

const LeagueSwitcherNoDeps = Html.component({
  name: "LeagueSwitcher",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>() }),
  model: Schema.Struct({ open: Schema.Boolean, view: Schema.Literals(VIEWS), mode: Schema.NullOr(Mode) }),
  message: SwitcherMessage,
  queries: {
    competitions: { query: ListCompetitions, args: () => ({}) },
    // Only once open: it reads every league's week, which nobody needs until they look.
    inbox: { query: GetInbox, args: ({ model }) => (model.open ? {} : undefined) },
  },
}).make({
  init: () => ({ open: false, view: DEFAULT_VIEW, mode: null }),
  update: {
    RequestedOpen: ($) => $.evolve({ open: true }).run(ReadPlace.make()),
    RequestedClose: ($) => $.evolve({ open: false }),
    ReadPlace: ($, { view, mode }) => $.evolve({ view, mode }),
    ClickedMode: ($) => {
      const mode = $.model.mode === "dark" ? "light" : "dark";

      return $.evolve({ mode }).run(PaintMode.make({ mode, chosen: true }).pipe(Command.asNoop));
    },
    ChoseModeElsewhere: ($, { mode }) => $.evolve({ mode }),
  },
  subscriptions: () => [chosenMode((mode) => SwitcherMessage.ChoseModeElsewhere({ mode }))],
  view: (h, model) => {
    const { competition, league } = h.props;

    // Every competition that can be played; the one on screen while the list loads.
    const competitions = AsyncResult.isSuccess(h.queries.competitions)
      ? h.queries.competitions.value.filter((c) => c.configured && !c.blocked)
      : [competition];

    const statuses = Option.getOrUndefined(AsyncResult.value(h.queries.inbox))?.leagues ?? [];

    const group = (c: Competition) =>
      LeagueGroup(h, {
        key: c.key,
        props: {
          competition: c,
          current: c.key === competition.key ? league.league_id : null,
          statuses: [...statuses],
          view: model.view,
        },
        onEmit: { Picked: () => SwitcherMessage.RequestedClose() },
      });

    const footer = (to: string, label: string) =>
      h.a.attrs({ href: to, class: cn(row, "flex-1") }).on("click", SwitcherMessage.RequestedClose()).children(label);

    // The rail's toggle, which a phone's league page has no rail for.
    const mode =
      model.mode !== null &&
      h.button
        .attrs({ type: "button", class: row })
        .on("click", SwitcherMessage.ClickedMode())
        .children(Icon(h, model.mode === "dark" ? "sun" : "moon", { class: "size-3.5" }), model.mode === "dark" ? "Light" : "Dark");

    return Popover(h, {
      key: "switcher",
      props: { open: model.open, side: "bottom", align: "start", sideOffset: 6, collisionPadding: 8 },
      onEmit: {
        RequestedOpen: () => SwitcherMessage.RequestedOpen(),
        RequestedClose: () => SwitcherMessage.RequestedClose(),
        Settled: () => undefined,
      },
      view: (popover) =>
        h.span.class("contents").children(
          // The page's heading is the league's name, which is also the way to another.
          h.h1.class("flex min-w-0 font-display text-[17px] leading-tight font-semibold tracking-tight md:text-[21px]").children(
            popover
              .trigger({
                element: h.button.attrs({
                  "aria-label": `${league.name}: switch league`,
                  class: cn(
                    "relative -mx-1 flex min-w-0 items-center gap-1 rounded-md px-1 text-left hover:bg-muted",
                    // A finger's height on a phone, from a line of type.
                    "max-md:after:absolute max-md:after:-inset-y-3 max-md:after:inset-x-0",
                    pressable,
                  ),
                }),
              })
              .children(
                h.span.class("truncate").children(league.name),
                Icon(h, "chevron-down", { class: "size-4 shrink-0 text-muted-foreground" }),
              ),
          ),
          popover.portal(h.div)?.children(
            popover.positioner(h.div.class("z-50")).children(
              popover
                .popup(
                  h.div.class(
                    "flex max-h-[min(32rem,calc(100dvh-6rem))] w-[min(20rem,calc(100vw-1rem))] origin-(--transform-origin) flex-col overflow-y-auto rounded-lg border border-border bg-popover p-1.5 text-popover-foreground shadow-lg transition-opacity duration-150 ease-out data-ending-style:opacity-0 data-starting-style:opacity-0 motion-reduce:transition-none",
                  ),
                )
                .children(
                  popover.title(h.h2.class("sr-only")).children("Leagues"),
                  competitions.map(group),
                  h.div
                    .class("mt-1 flex flex-col gap-0.5 border-t border-border pt-1")
                    .children(
                      footer(AppRoute.print(AppRoute.Landing()), "All leagues"),
                      h.div.class("flex items-center gap-0.5").children(footer(AppRoute.print(AppRoute.Settings()), "Settings"), mode),
                    ),
                ),
            ),
          ),
        ),
    });
  },
});

export const LeagueSwitcher = LeagueSwitcherNoDeps.pipe(Component.provide(ReadPlace.layer));
