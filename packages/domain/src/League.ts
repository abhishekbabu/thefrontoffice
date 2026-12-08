import { Schema } from "effect"

/** One team in the league, addressable so its roster can be opened: `TeamRef` in `domain/models/league.py`. */
export class TeamRef extends Schema.Class<TeamRef>("@fo/domain/TeamRef")({
  team_id: Schema.String.annotate({ description: "Identifier this platform uses for a team, roster or entry." }),
  name: Schema.String,
  detail: Schema.String.annotate({ description: "Record, manager, or however the league identifies them." }),
  url: Schema.String.annotate({ description: "This team on its own platform, where there is such a page." }),
  is_mine: Schema.Boolean,
}) {}
