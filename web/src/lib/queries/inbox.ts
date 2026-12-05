/** What needs the manager now, across every league. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, FRESH, fetching, type Answer } from "@/lib/queries/cache";

/** Every league's pressing to-do items, soonest lock first, and the leagues that could not be read. */
export type Inbox = Answer<typeof api.inbox>;

export type InboxItem = Inbox["items"][number];

export type InboxFailure = Inbox["failures"][number];

/** Asked once for every league: the server reads them at once, and a league that fails is its own failure. */
export class GetInbox extends Query.Service<GetInbox>()("api/Inbox", {
  success: wire<Inbox>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(() => fetching(api.inbox));
}
