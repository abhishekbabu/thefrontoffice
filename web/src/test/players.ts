import type { RoleDependence } from "@/components/league/roles/role-chip";
import type { PlayerCard, PlayerComparison, PlayerDetail } from "@/lib/types";

/** A row of a player table as the app receives it: a name and nothing else, with whatever a test sets. */
export function cardOf(id: string, extra: Partial<PlayerCard> = {}): PlayerCard {
  return {
    player_id: id,
    club: "",
    helps: [],
    standing: {},
    this_week: null,
    folded: [],
    folded_over: "",
    lineup: null,
    columns: { Player: id },
    values: {},
    pickup: null,
    claim: null,
    ruled_out: false,
    notes: {},
    tones: {},
    expected_return: null,
    dependence: null,
    dependences: [],
    market: null,
    as_of: null,
    range: null,
    roles: { Player: "player" },
    ...extra,
  };
}

/** A player as the drawer receives him, with nothing in it but what a test sets. */
export function playerDetail(extra: Partial<PlayerDetail> = {}): PlayerDetail {
  return {
    player_id: "1",
    name: "Player",
    position: "WR",
    team: "DAL",
    team_name: "",
    team_logo_url: "",
    headline: "",
    headline_label: "",
    note: "",
    note_date: "",
    url: "",
    image_url: "",
    tone: "neutral",
    rank: "",
    available: false,
    owner: "",
    owner_id: "",
    tabs: [],
    groups: [],
    tables: [],
    moves: [],
    moves_tab: "",
    news_tab: "",
    latest: null,
    deferred: [],
    expected_return: null,
    dependences: [],
    track_record: [],
    market: null,
    playoff_run: null,
    ...extra,
  };
}

/** Two players side by side, as a comparison arrives: an add and the drop it pays for. */
export const REED_WHITE: PlayerComparison = {
  players: [
    playerDetail({ player_id: "p.1", name: "Paul Reed", headline: "12.3" }),
    playerDetail({ player_id: "p.2", name: "Coby White", headline: "4.9" }),
  ],
  tables: [
    {
      title: "This week",
      tab: "",
      columns: ["Paul Reed", "Coby White"],
      rows: [{ label: "Value a game", values: ["12.3", "4.9"], tone: "neutral", better: "higher", best: [0] }],
      absent: "—",
    },
  ],
};

/** A role hanging on Brock Bowers, out and due back 12 Dec, read the way `direction` says. */
export function role(direction: RoleDependence["direction"], extra: Partial<RoleDependence> = {}): RoleDependence {
  return {
    direction,
    teammates: [
      {
        name: "Brock Bowers",
        player_id: "te1",
        position: "TE",
        status: "O",
        expected_return: {
          day: "2026-12-12",
          firm: true,
          source: "ESPN",
          status: "Out",
          word: "",
          as_of: "2026-12-01",
          url: "",
        },
      },
    ],
    back: direction !== "boosted",
    measure: "pts",
    without: 11.2,
    games: 3,
    alongside: 6.1,
    alongside_games: 8,
    label: "Without Brock Bowers (TE, O)",
    figures: "11.20/game in 3 games · 6.10 with",
    tone: "good",
    ...extra,
  };
}
