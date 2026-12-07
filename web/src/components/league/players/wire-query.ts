/**
 * What the Players table asks the server for: a tab, a need, a column, the filters.
 *
 * One function from the page's choices to the query, so the tabs and the
 * chips stay one vocabulary with what the server ranks by.
 */
import type { SortState } from "@/components/ui/data-table";
import type { AppRoute } from "@/lib/route";

/** The server's order by your needs: the to-do list's adds, then fit. */
const NEEDS_SORT = "needs";

/** A page of the wire, as the table asks for it. */
export type Asked = {
  readonly offset: number;
  readonly search: string;
  readonly position: string;
  /** One club's players alone, as the table abbreviates it; empty keeps every club. */
  readonly club: string;
  readonly view: string;
  readonly pickup: string;
  readonly ids: readonly string[];
  readonly sort: string;
  readonly descending: boolean;
};

/** The first page ranked by your needs, as the page opens on it. */
export const NEEDS: Asked = {
  offset: 0,
  search: "",
  position: "",
  club: "",
  view: "",
  pickup: "",
  ids: [],
  sort: NEEDS_SORT,
  descending: true,
};

/** The club the address keeps the wire to (`?club=LAL`, a schedule grid's link); empty for every club. */
export function clubOf(route: AppRoute): string {
  return route._tag === "View" ? (route.search.club ?? "") : "";
}

/** A view of the competition's own (Sleeper's Trending, IR), as a tab id. */
const VIEW = "view:";

/** Your own team's needs, as the table reads them. */
export type Short = {
  readonly format: "categories" | "points";
  readonly weak: readonly string[];
  readonly fewer_wins: readonly string[];
};

/** What the page has chosen. */
type Choices = {
  readonly tab: string;
  readonly need: string;
  readonly sort: SortState | null;
  readonly search: string;
  readonly position: string;
  /** The club the address asks for (`?club=`), from the schedule grid. */
  readonly club?: string | undefined;
  readonly offset: number;
};

/**
 * The query for `choices`: a column clicked orders by it; else a need picked
 * ranks by that category alone (more of it first, less where the league wins
 * it by less), or in a points league keeps that position; else the tab's
 * order — your needs, the competition's own value, streamers or keepers by
 * your needs, the starred players, or one of the competition's own lists.
 * Undefined for the Watchlist before it has loaded, or with nobody on it:
 * an empty list of ids asks for everyone.
 */
export function asked(choices: Choices, needs: Short | null, watched: readonly string[] | null): Asked | undefined {
  const base: Asked = {
    ...NEEDS,
    search: choices.search,
    position: choices.position,
    club: choices.club ?? "",
    offset: choices.offset,
  };

  const tab = choices.tab;

  let query: Asked =
    tab === "value"
      ? { ...base, sort: "" }
      : tab === "streamer" || tab === "keeper"
        ? { ...base, pickup: tab }
        : tab.startsWith(VIEW)
          ? { ...base, sort: "", view: tab.slice(VIEW.length) }
          : base;

  if (tab === "watch") {
    if (watched === null || watched.length === 0) return undefined;

    query = { ...query, ids: watched };
  }

  const need = needs !== null && needs.weak.includes(choices.need) ? choices.need : "";

  if (need && needs?.format === "points") query = { ...query, position: choices.position || need };
  else if (need) query = { ...query, sort: need, descending: !needs?.fewer_wins.includes(need) };

  if (choices.sort !== null) query = { ...query, sort: choices.sort.column, descending: choices.sort.descending };

  return query;
}

/**
 * The tabs a page offers: by your needs and by value always; streamers and
 * keepers where the wire marks its rows so; the watchlist where its players
 * can be starred; then the competition's own lists.
 */
export function tabsOf(page: {
  readonly players: readonly { readonly pickup?: string | null }[];
  readonly watchable: boolean;
  readonly views: readonly string[];
} | null): { id: string; label: string }[] {
  const marked = page?.players.some((p) => p.pickup) ?? false;

  return [
    { id: "needs", label: "Fits needs" },
    { id: "value", label: "Value" },
    ...(marked
      ? [
          { id: "streamer", label: "Streamers" },
          { id: "keeper", label: "Keepers" },
        ]
      : []),
    ...(page?.watchable ? [{ id: "watch", label: "Watchlist" }] : []),
    ...(page?.views ?? []).map((view) => ({ id: `${VIEW}${view}`, label: view })),
  ];
}
