import { Layer } from "effect";
import {
  GetCaptureStatus,
  GetCapabilities,
  GetLoginState,
  GetSettings,
  ListCompetitions,
  ListLeagues,
} from "@/lib/queries/app";
import { GetBuild, GetBuildBuy, GetProfile } from "@/lib/queries/builds";
import { GetTurns, OpenChat } from "@/lib/queries/chat";
import { GetFreshness } from "@/lib/queries/freshness";
import { GetInbox } from "@/lib/queries/inbox";
import { GetAccuracy, GetMoves } from "@/lib/queries/moves";
import { GetLuck, GetRace } from "@/lib/queries/luck";
import { GetFreeAgentCalls, GetFreeAgents } from "@/lib/queries/free-agents";
import { GetComparison, GetPlayer, GetPlayerTab, SearchPlayers } from "@/lib/queries/players";
import { EvaluateOffer, GetCounters, GetShop, GetTradeLog, GetTrades, GetTradeWindow } from "@/lib/queries/trades";
import { GetManagers } from "@/lib/queries/managers";
import { GetTeamNeeds } from "@/lib/queries/needs";
import { GetPlanner } from "@/lib/queries/planner";
import { GetUsageTrends } from "@/lib/queries/trends";
import { GetPlans } from "@/lib/queries/plans";
import { GetOutlook, GetRoster, GetSeason, GetTeamRoster, GetUntouchables, ListTeams } from "@/lib/queries/teams";
import { GetWatchlist } from "@/lib/queries/watch";
import { GetDayOf, GetGamesOf, GetJudgment, GetScheduleGrid, GetWeek, GetWeekOf } from "@/lib/queries/week";

/** Every query's fetch, provided once by the app's root and by a test of any part of it. */
export const QueriesLayer = Layer.mergeAll(
  GetCapabilities.layer,
  ListCompetitions.layer,
  ListLeagues.layer,
  GetInbox.layer,
  GetSettings.layer,
  GetLoginState.layer,
  GetCaptureStatus.layer,
  GetFreshness.layer,
  GetTurns.layer,
  OpenChat.layer,
  GetWeek.layer,
  GetWeekOf.layer,
  GetDayOf.layer,
  GetGamesOf.layer,
  GetScheduleGrid.layer,
  GetJudgment.layer,
  GetRoster.layer,
  GetUntouchables.layer,
  GetPlans.layer,
  GetWatchlist.layer,
  GetSeason.layer,
  GetProfile.layer,
  GetBuild.layer,
  GetBuildBuy.layer,
  GetMoves.layer,
  GetPlanner.layer,
  GetAccuracy.layer,
  GetLuck.layer,
  GetRace.layer,
  ListTeams.layer,
  GetTeamNeeds.layer,
  GetManagers.layer,
  GetUsageTrends.layer,
  GetTeamRoster.layer,
  GetOutlook.layer,
  GetTrades.layer,
  EvaluateOffer.layer,
  GetCounters.layer,
  GetShop.layer,
  GetTradeWindow.layer,
  GetTradeLog.layer,
  GetComparison.layer,
  SearchPlayers.layer,
  GetPlayer.layer,
  GetPlayerTab.layer,
  GetFreeAgents.layer,
  GetFreeAgentCalls.layer,
);
