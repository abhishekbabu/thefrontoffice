import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Cause, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueCard, PublicCard } from "@/components/league/inbox/cards";
import { type LeagueBrief, lockOf, nextLock, sections } from "@/components/league/inbox/sections";
import { Badge } from "@/components/ui/badge";
import { ErrorNote, RemedyAction } from "@/components/ui/error-note";
import { Icon } from "@/components/ui/icon";
import { Meta } from "@/components/ui/label";
import { ListCard } from "@/components/ui/list";
import { Loading } from "@/components/ui/state";
import { failure } from "@/lib/api";
import { GetInbox, type InboxFailure, type InboxItem } from "@/lib/queries/inbox";
import type { Competition, League } from "@/lib/types";
import { everyMinute } from "@/lib/locks";
import { wire } from "@/lib/wire";

const LandingMessage = UiSchema.TaggedEnum({
  ClickedLeague: { brief: wire<LeagueBrief>() },
  ClickedItem: { item: wire<InboxItem>() },
  /** The time now, each minute: what a near lock counts down from. */
  Ticked: { now: Schema.Number },
});

/** `Picked`: the league chosen, with the competition it is in. The shell opens it. */
export const LandingEvents = UiSchema.TaggedEnum({
  Picked: { competition: wire<Competition>(), league: wire<League>() },
});

/** The league a brief is of, as every other page addresses it. */
const leagueOf = (brief: LeagueBrief): League => ({
  league_id: brief.league_id,
  name: brief.league,
  detail: brief.detail,
  url: brief.url,
  public: brief.public,
});

/**
 * What the app opens on: every league you are in, across every competition, one card each — where its week
 * stands, then what it needs — with the leagues you pinned first and the public ones folded into one card.
 *
 * The alternative — dropping straight into whichever competition happened to be configured first — silently
 * picks for you, and with three competitions and several leagues each it is picking wrong most of the time.
 */
export const Landing = Html.component({
  name: "Landing",
  props: Schema.Struct({ competitions: wire<Competition[]>() }),
  model: Schema.Struct({ now: Schema.Number }),
  message: LandingMessage,
  events: LandingEvents,
  queries: {
    // One endpoint for every league: the server reads them at once, and a league that fails is its own failure.
    inbox: { query: GetInbox, args: () => ({}) },
  },
}).make({
  init: () => ({ now: Date.now() }),
  subscriptions: () => [everyMinute((now) => LandingMessage.Ticked({ now }))],
  update: {
    Ticked: ($, { now }) => $.evolve({ now }),
    ClickedLeague: ($, { brief }) => {
      const competition = $.props.competitions.find((c) => c.key === brief.key);

      return competition === undefined ? $.model : $.emit(LandingEvents.Picked({ competition, league: leagueOf(brief) }));
    },
    ClickedItem: ($, { item }) => {
      const competition = $.props.competitions.find((c) => c.key === item.key);

      if (competition === undefined) return $.model;

      const inbox = $.queries.inbox;

      const brief = AsyncResult.isSuccess(inbox)
        ? inbox.value.leagues.find((b) => b.key === item.key && b.league_id === item.league_id)
        : undefined;

      const league = brief ? leagueOf(brief) : { league_id: item.league_id, name: item.league, detail: "", url: "", public: false };

      return $.emit(LandingEvents.Picked({ competition, league }));
    },
  },
  view: (h, model) => {
    const { competitions } = h.props;
    const configured = competitions.filter((competition) => competition.configured);
    const missing = competitions.filter((competition) => !competition.configured);
    const blocked = configured.filter((competition) => competition.blocked);

    const label = (key: string) => competitions.find((competition) => competition.key === key)?.label ?? key;
    const inbox = h.queries.inbox;
    const found = AsyncResult.isSuccess(inbox) ? inbox.value : null;

    const opens = {
      league: (brief: LeagueBrief) => LandingMessage.ClickedLeague({ brief }),
      item: (item: InboxItem) => LandingMessage.ClickedItem({ item }),
    };

    const next = found === null ? undefined : nextLock(found.items, model.now);
    const split = found === null ? null : sections(found);

    // Stated once, with the action, rather than left to fail on the first click into the competition.
    const unavailable = (competition: Competition) =>
      h.div.key(`blocked/${competition.key}`).children(
        ListCard(h, {
          title: competition.label,
          aside: [Badge(h, { variant: "warn", appearance: "status" }).children("unavailable")],
          children: [
            competition.blocked &&
              h.div.class("flex flex-col items-start gap-3 px-4 py-3").children(
                h.p.class("max-w-[70ch] text-[13px] leading-relaxed text-muted-foreground").children(competition.blocked.detail),
                competition.blocked.remedy &&
                  RemedyAction(h, { key: competition.key, props: { remedy: competition.blocked.remedy } }),
              ),
          ],
        }),
      );

    // Beside the leagues rather than in place of them: one platform being down says nothing about the others.
    const failed = (entry: InboxFailure) =>
      h.div.key(`failed/${entry.key}/${entry.league_id}`).class("border-t border-border first:border-t-0").children(
        Meta(h, { as: "div", class: "px-4 pt-3" }).children(entry.league || label(entry.key)),
        ErrorNote(h, { error: failure(entry.error, ""), key: `failed/${entry.key}/${entry.league_id}`, class: "mx-4 mt-1.5 mb-3" }),
      );

    return h.div.class("mx-auto max-w-3xl px-4 py-10 md:px-6").children(
      h.div.class("flex items-center gap-3").children(
        h.span
          .class("flex size-9 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground")
          .children(Icon(h, "trophy", { class: "size-5", strokeWidth: 2.25 })),
        h.div.class("min-w-0").children(
          h.h1.class("font-display text-2xl font-semibold tracking-tight").children("The Front Office"),
          h.p
            .class("truncate font-mono text-[12px] text-muted-foreground")
            .children(next ? `Next lock: ${lockOf(next, model.now)} · ${next.league}` : "Every league, what it needs"),
        ),
      ),
      configured.length > 0 &&
        h.div.class("mt-8 flex flex-col gap-4").children(
          AsyncResult.isInitial(inbox) && Loading(h, { lines: 3 }),
          AsyncResult.isFailure(inbox) && ErrorNote(h, { error: Cause.squash(inbox.cause), key: "inbox" }),
          ...(split?.own ?? []).map((section) => LeagueCard(h, { section, now: model.now, opens })),
          split !== null && split.public.length > 0 && PublicCard(h, { sections: split.public, now: model.now, opens }),
          found !== null &&
            found.failures.length > 0 &&
            h.div.key("failures").children(
              ListCard(h, { title: "Could not read", count: `${found.failures.length}`, children: found.failures.map(failed) }),
            ),
          ...blocked.map(unavailable),
        ),
      missing.length > 0 &&
        h.p
          .class("mt-6 text-[13px] text-muted-foreground")
          .children(
            `${missing.map((competition) => competition.label).join(" and ")} ${missing.length === 1 ? "is" : "are"} not configured. Add credentials in Settings.`,
          ),
    );
  },
});
