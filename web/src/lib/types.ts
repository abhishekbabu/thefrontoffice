/**
 * The API's types, named once for the client: each the contract's own model
 * (`@fo/domain`, or `@fo/api` for what only the HTTP layer says), so a field
 * the server adds arrives with the schema that decodes it.
 */
import type { Action, LeagueRef } from "@fo/domain";
import type { PlayerOrder as Order, PlayerQuery } from "@fo/api";
import type { Schema } from "effect";

export type {
  Action,
  ActivityRow,
  CaptureStatus,
  CategoryLine,
  ErrorCode,
  ItemDecision,
  ItemMark,
  Judgment,
  LeagueSchedule,
  Match,
  Move,
  MovePlayer,
  Outlook,
  PlayerCall,
  PlayerCard,
  PlayerComparison,
  PlayerDetail,
  PlayerPage,
  PlayerRef,
  Remedy,
  ScheduleRow,
  ScoutReport,
  Side,
  Slate,
  Spot,
  Stat,
  StatTable,
  Subject,
  Summary,
  TaskVerdict,
  TeamRef,
  TradeIdea,
  Trades,
  WeekRange,
} from "@fo/domain";

export type { Capabilities, Competition, ErrorBody, LoginState, Setting, SettingsGroup, Turn } from "@fo/api";

export type League = LeagueRef;

export type Urgency = Action["urgency"];

/** What an add is for: this week's games, or the rest of the season. */
export type Pickup = NonNullable<Action["pickup"]>;

/** A column to order players by, and which way: the competition's own ranking unless one is named. */
export type PlayerOrder = Schema.Struct.Type<typeof Order>;

/** What to ask for: the competition's own ranking unless a column is named. */
export type FreeAgentQuery = Schema.Struct.Type<typeof PlayerQuery>;
