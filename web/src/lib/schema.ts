/**
 * Generated from the API's OpenAPI schema by `just api-types`. Do not edit:
 * change the Python models, then regenerate. `just check-web` fails on drift.
 */

export interface paths {
    "/api/competitions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Sports
         * @description Every competition, including ones this machine has no credentials for.
         *
         *     Unconfigured ones are returned rather than hidden so the UI can say
         *     what to set instead of silently offering less than it could.
         */
        get: operations["list_sports"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Capabilities
         * @description What this installation can actually do.
         *
         *     Read before anything is offered. Without a key there is no analysis to
         *     give, so nothing that needs one is shown — rather than shown and then
         *     refused, which is a click spent learning the app cannot do it.
         */
        get: operations["capabilities"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Leagues
         * @description Every league this account plays in for the competition `key` names: 'nba-yahoo', never a bare 'nba'.
         */
        get: operations["list_leagues"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refresh
         * @description Drop what is kept of one league that a move or a new week changes, so its pages read the platform again.
         *
         *     Each read is kept as long as its answer usually holds — a Yahoo roster an
         *     hour — which is too long right after the manager has made a move.
         */
        post: operations["refresh"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/freshness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Freshness
         * @description How current one league's pages are, for the banner above every page: read from what is kept, contacting
         *     nothing; whether its platform's session can be renewed from the browser here, and synced now on request.
         */
        get: operations["freshness"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inbox": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Inbox
         * @description Each ready league's to-do items due this week and not hidden, in one order.
         *
         *     A league that fails is listed as its own failure beside the rest, rather than failing the whole inbox:
         *     one platform being down says nothing about what the others need.
         */
        get: operations["inbox"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/pins": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Pins
         * @description Every pinned league, in the order pinned: read without reading any league.
         */
        get: operations["pins"];
        put?: never;
        /**
         * Pin
         * @description Pin one league to head the landing page, or take its pin off; every pinned league after it.
         */
        post: operations["pin"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read Settings
         * @description Every configurable value, grouped by what it unlocks, with secrets reported as present or absent.
         *
         *     A secret's contents never leave the process. There is nothing the UI can
         *     do with the characters of an API key that it cannot do with the fact
         *     that one is set, and a page that renders them puts them in screenshots.
         */
        get: operations["read_settings"];
        /**
         * Save Settings
         * @description Write values to .env and re-read configuration into the running app.
         *
         *     Rejects any key no setting reads rather than writing it: a line nothing
         *     picks up looks saved and changes nothing, which is the exact failure
         *     this endpoint exists to prevent.
         */
        put: operations["save_settings"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/platforms/{platform}/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Login State */
        get: operations["login_state"];
        put?: never;
        /**
         * Start Login
         * @description Begin the platform's handshake and return at once.
         *
         *     The browser tab it opens is on this machine — the server and the person
         *     are the same place — but the click cannot be waited on inside a request,
         *     so progress is reported through the companion GET.
         */
        post: operations["start_login"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/platforms/{platform}/capture": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Capture Status
         * @description When the platform's browser sync last stored anything, for Settings to say beside the bookmark,
         *     and whether its session can be renewed from the browser here.
         */
        get: operations["capture_status"];
        put?: never;
        /**
         * Ingest Capture
         * @description Store what the sync bookmark fetched before replying: the hand-over is the only copy.
         */
        post: operations["ingest_capture"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/platforms/{platform}/session/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Renew Session
         * @description Save the session the person's browser holds now as the platform's cookie, reading it that way from now on.
         *
         *     Answers how many cookies were kept and whether they changed, never a value:
         *     the cookie goes from the browser to `.env` and nowhere else.
         */
        post: operations["renew_session"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/platforms/{platform}/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Sync Run
         * @description The last sync asked of the platform: running, done with how many reads it stored, or failed and why.
         */
        get: operations["sync_run"];
        put?: never;
        /**
         * Start Sync
         * @description Fetch again what the platform holds stale, of `league` or of every league where empty, and return at once.
         *
         *     The background sync does the same when due; this is it asked for now. It
         *     runs on a thread, so progress is reported through the companion GET, and a
         *     second request while one runs is answered with that one.
         */
        post: operations["start_sync"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/platforms/{platform}/capture/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Capture Plan
         * @description What the sync bookmark should fetch next, for the comma-separated league keys it has found so far.
         *
         *     Called from the platform's own page, so the bookmark knows nothing of
         *     what the app reads: it fetches what this says, hands it back, and asks
         *     again until there is nothing new to fetch.
         */
        get: operations["capture_plan"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/roster": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Roster
         * @description One card per player, with per-competition columns rendered generically, in the order asked.
         *
         *     The columns are the competition's own vocabulary — FPL sends Price and xGI,
         *     football sends Depth — so the client reads whatever keys arrive rather
         *     than being taught each competition. Ordered here, by the rule a page of
         *     the wire is, so a column sorts alike on every table. Each call on a
         *     player's price is kept for the accuracy page as it first appears.
         */
        get: operations["roster"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/players/trends": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Usage Trends
         * @description Whose share of the game is moving: yours, and the biggest rising roles on the wire and the league's rosters.
         */
        get: operations["usage_trends"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/players/{player_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Player
         * @description Everything worth knowing about one player, when someone asks; the call on his price kept as on a roster.
         */
        get: operations["player"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/players/{player_id}/tabs/{tab}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Player Tab
         * @description One tab of a player's drawer that is read only when opened (`PlayerDetail.deferred`), its call said as the
         *     drawer says it.
         */
        get: operations["player_tab"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Compare
         * @description Up to four players side by side, from what each one's drawer shows.
         */
        get: operations["compare"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/players": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search Players
         * @description Players whose name holds `search`, rostered or not, for a comparison to add.
         */
        get: operations["search_players"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/untouchables": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Untouchables
         * @description The players on your roster you marked untouchable: never a drop, a trade away or a sale.
         *
         *     A read: a mark on a player no longer yours is hidden, against the roster as it reads now, never deleted.
         */
        get: operations["untouchables"];
        put?: never;
        /**
         * Mark Untouchable
         * @description Mark one player untouchable, or clear his mark; every untouchable in the league after it.
         */
        post: operations["mark_untouchable"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/plans": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Plans
         * @description Every move planned in the league for a later day, soonest first.
         */
        get: operations["plans"];
        put?: never;
        /**
         * Plan Move
         * @description Plan a move for its day; every move planned after it. A drop of an untouchable is refused.
         */
        post: operations["plan_move"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/plans/{move_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Replan Move
         * @description Change one planned move, keeping its id; every move planned after it. A drop of an untouchable is refused.
         */
        put: operations["replan_move"];
        post?: never;
        /**
         * Unplan Move
         * @description Forget one planned move; every move planned after it.
         */
        delete: operations["unplan_move"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/watchlist": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Watchlist
         * @description The free agents you starred: the to-do list names an add for one once his role opens.
         */
        get: operations["watchlist"];
        put?: never;
        /**
         * Mark Watched
         * @description Star one player, or clear his star; the watchlist after it.
         */
        post: operations["mark_watched"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/week": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Week
         * @description Where the team stands this week, before any report is asked for.
         *
         *     The page would otherwise be blank for as long as a model call takes,
         *     showing nothing the app already knows. To-do items carry what the
         *     manager decided about them — dismissed, snoozed, or back since.
         */
        get: operations["week"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/weeks/{week}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Week Of
         * @description Another week of the season: one played as it finished, one to come as the rosters project.
         *
         *     The week being played is `/week`'s, with its to-do list and its
         *     forecast; this answers the rest, with neither. Offered only where a
         *     competition can, so one that cannot refuses rather than answering
         *     with the week being played.
         */
        get: operations["week_of"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/weeks/{week}/games": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Games Of
         * @description The real games of any week of the season, the week being played included, and its byes.
         */
        get: operations["games_of"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/grid": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Schedule Grid
         * @description Every club's games over the league's lineup periods from `week`, the one being played without one.
         */
        get: operations["schedule_grid"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/weeks/{week}/day": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Day Of
         * @description One day of a week, where lineups are set day by day: today's where the week holds it, else its first. A day
         *     of the week being played carries the week's margins as they stood entering it (`Summary.contest`).
         */
        get: operations["day_of"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/items": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide
         * @description Dismiss, snooze or restore one to-do item; what the decision makes of it, for its row to show.
         */
        post: operations["decide"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/free-agents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Free Agents
         * @description One page of who is still out there, best first.
         *
         *     Ordering happens here rather than in the client because a football pool
         *     is four thousand players: a client holding fifty of them can only
         *     reorder those fifty, which is a worse answer than none.
         */
        get: operations["free_agents"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/free-agents/calls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Kept Calls
         * @description The kept call on each free agent on screen, without asking the model anything.
         *
         *     What lets the wire show its calls on load. A player whose situation
         *     has moved since his call comes back marked stale.
         */
        get: operations["kept_calls"];
        put?: never;
        /**
         * Judge Free Agents
         * @description A call on each of the free agents on screen, to show on their rows.
         */
        post: operations["judge_free_agents"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/teams": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Teams
         * @description Everyone in the league, so their rosters can be opened.
         */
        get: operations["teams"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/teams/needs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Team Needs
         * @description Each team's needs, yours first: what it is short of, has to spare, and has coming back with no room.
         */
        get: operations["team_needs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/teams/managers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Team Managers
         * @description How each manager plays, from the season's moves, and what blind bids have won, where waivers take them.
         */
        get: operations["team_managers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/teams/{team_id}/roster": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Team Roster
         * @description Somebody else's squad, in the same columns as your own, ordered as yours is; calls said as form while the
         *     league takes no trades.
         */
        get: operations["team_roster"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/teams/{team_id}/outlook": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Team Outlook
         * @description Somebody else's next few weeks as their roster stands, as `/outlook` reads your own.
         */
        get: operations["team_outlook"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/season": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Season
         * @description The league beyond this week: the season, the table, the real games.
         *
         *     Separate from `/week` because it answers a different question and
         *     costs requests the week does not need — nobody checking their lineup
         *     should wait on the whole season's fixtures.
         */
        get: operations["season"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/race": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Race
         * @description Every team's playoff race this week: what this week's results clinch or end, with the season's chances. Null
         *     once the regular season is over. Its own route: it plays the season out, which no other page waits on.
         */
        get: operations["race"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/outlook": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Outlook
         * @description Your next few weeks as your roster stands, and a pickup for any that comes up short.
         *
         *     Offered only where a competition can project them, as trades are, so
         *     one that cannot refuses rather than answering with no weeks.
         */
        get: operations["outlook"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/planner": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Planner
         * @description The moves worth making over the periods ahead, when to make each, and when to keep a free one for later.
         */
        get: operations["planner"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/moves": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Moves
         * @description The moves the app suggested that you made, newest first: why each was suggested then, and how it has gone.
         *
         *     How it has gone is there only where the competition can say what its players scored since.
         */
        get: operations["moves"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/season/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Category Profile
         * @description Every settled week against every category, with each category's record; empty in a points league.
         */
        get: operations["category_profile"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/build": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Build
         * @description The categories punted, the builds the roster fits best, and what the chosen one changes; empty in a points
         *     league.
         *
         *     Its own request: fitting reads the weeks left as the trades do, seconds the season page should not wait on.
         */
        get: operations["build"];
        /**
         * Choose Build
         * @description Keep a build for the league, which the wire ranked by your needs and the trades are then priced under.
         */
        put: operations["choose_build"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/build/buy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Build Buy
         * @description The trade the chosen build points to: the player it would sell, shopped under it. Its own request, a trade
         *     search being seconds; kept for the day.
         */
        get: operations["build_buy"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/accuracy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Accuracy
         * @description How good the calls have been: each week's chance against its result, and each streamer and trade made
         *     against what followed. Only what was kept: a week forecast before keeping began is not in it.
         */
        get: operations["accuracy"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/luck": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Luck
         * @description The season played: your record against your all-play one, every team's luck, and your lineups against the
         *     best ones. Its own route: it reads every week played, which no other page waits on.
         */
        get: operations["luck"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Trades
         * @description The trades that would most raise your playoff chance and that the other side gains from too.
         *
         *     Its own route because it plays the season out once per trade tried —
         *     seconds, not the instant a table should take to appear.
         */
        get: operations["trades"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades/window": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Trade Window
         * @description Whether the league takes trades now, and why not: read without pricing anything, so a page asks it before it
         *     offers to shop a player or weigh an offer.
         */
        get: operations["trade_window"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades/offer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Offer
         * @description Any offer, priced as a trade worth offering is, with the call on it: a what-if, kept nowhere.
         *
         *     A read: nothing is sent to the league and nothing kept, so the trade log never reads a look as an offer.
         */
        get: operations["offer"];
        put?: never;
        /**
         * Record Offer
         * @description An offer you received, priced as the GET prices it, its call kept for the trade log to read the trade it
         *     becomes against; asked again, the call on the same players is replaced.
         *
         *     Nothing is sent to the league.
         */
        post: operations["record_offer"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades/offer/counters": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Counters
         * @description The counters to an offer received worth sending back, best first, each pitched on the partner's needs.
         *
         *     Its own request beside the offer's: it plays the season out once per counter tried, seconds the verdict
         *     should not wait on.
         */
        get: operations["counters"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades/shop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Shop
         * @description Where one of your players could go: the trades giving him, with every team or `team_id`, each called as an
         *     offer would be.
         *
         *     Its own request: it plays the season out once per target, seconds the page should not wait on.
         */
        get: operations["shop"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/trades/log": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Trade Log
         * @description The trades you made this season, each with its call as an offer and both sides' scoring since.
         */
        get: operations["trade_log"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/judgment": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Judgment
         * @description The league's last judgment, or null — read without asking the model anything.
         *
         *     What lets the week show its verdicts on load: judging is a click,
         *     and a reload should not throw the answer away.
         */
        get: operations["judgment"];
        put?: never;
        /**
         * Judge
         * @description Judge the week's to-do list — or return the kept judgment where nothing has changed.
         */
        post: operations["judge"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/competitions/{key}/leagues/{league_id}/chats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Open Chat
         * @description Open the conversation that follows you around this league.
         *
         *     Briefed on nothing yet: each question says what is on screen, and is
         *     briefed on whatever of that it has not seen. Its turns are then read and
         *     asked by its id, like any other conversation.
         */
        post: operations["open_chat"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chats/{chat_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Turns
         * @description What has been said in a conversation so far — what a page reopened on it shows.
         *
         *     An id this process does not hold is `chat_expired`, the client's cue to open another.
         */
        get: operations["turns"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chats/{chat_id}/turns": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ask
         * @description Ask the next question in an open conversation; every turn so far, the answer last.
         *
         *     The whole conversation rather than the answer alone, so the client shows
         *     what the server holds instead of keeping a copy of its own in step.
         */
        post: operations["ask"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * Absence
         * @description One player you rostered, out hurt over the weeks counted.
         */
        Absence: {
            /** Player Id */
            player_id: string;
            /** Player */
            player: string;
            /**
             * Missed
             * @description The games his club played while he was out hurt.
             */
            missed: number;
            /**
             * Started
             * @description Of those, the games a healthy lineup would have started him over whoever did, or in a slot left empty.
             */
            started: number;
            /**
             * Lost
             * @description What those starts would have added, in fantasy points; None where weeks are won on categories.
             */
            lost: number | null;
        };
        /**
         * Acceptance
         * @description Whether the other side would take a trade, and why: carried in a word, not a colour.
         */
        Acceptance: {
            /**
             * Likelihood
             * @enum {string}
             */
            likelihood: "likely" | "maybe" | "long_shot";
            /**
             * Reasons
             * @description Why, the deciding reason first: 'they give a top-10 name for a top-60', 'their lineup loses 0.07 categories a week'.
             */
            reasons: string[];
            /**
             * Gap
             * @description What they give up in perceived price beyond what they get, 1 being the pool's first name; null where the platform publishes no signal to price names on.
             */
            gap: number | null;
            /**
             * Tolerated
             * @description The widest gap the league's managers take, from its completed trades where any.
             */
            tolerated: number | null;
        };
        /** @enum {string} */
        Access: "live" | "ok" | "expired" | "capture";
        /**
         * Accuracy
         * @description How good the app's calls have been in one league, from what it kept.
         */
        Accuracy: {
            /**
             * Since
             * @description When the earliest record was kept; None before any.
             */
            since: string | null;
            /** @description Each week's chance against its result; None where the league's weeks are not forecast. */
            weeks: components["schemas"]["Calibration"] | null;
            /** @description Each category's chance against its result; None outside a week won on categories. */
            categories: components["schemas"]["Calibration"] | null;
            /**
             * Grades
             * @description One line per kind of call made.
             */
            grades: components["schemas"]["CallGrade"][];
            /**
             * Calls
             * @description Every call graded, newest first.
             */
            calls: components["schemas"]["GradedCall"][];
            /** @description How the projections fared on your players; None where the league keeps none. */
            projections: components["schemas"]["ProjectionErrors"] | null;
            /** @description Every settled week of every league forecast, pooled: shown where this league's own buckets are too thin (`THIN`). None otherwise. */
            pooled: components["schemas"]["Calibration"] | null;
            /**
             * Pooled Leagues
             * @description The leagues `pooled` is drawn from.
             * @default 0
             */
            pooled_leagues: number;
            /** @description Every finished week's matchups replayed after the fact, not the calls as made: what the live chances cannot yet show early on. None where the league's weeks cannot be rebuilt. */
            replayed: components["schemas"]["Calibration"] | null;
            /**
             * History
             * @description Each week `weeks` and `categories` read, newest first: the call as kept, or the week `replayed` where no call was kept before it began.
             */
            history: components["schemas"]["KeptForecast"][];
        };
        /**
         * Action
         * @description One decision the week asks of the manager, and why it is one.
         *
         *     Computed from league state, never by a model: a starter ruled out or a slot
         *     left empty is a fact, and the list has to be right before anything is
         *     asked to judge it.
         */
        Action: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "lineup" | "waiver" | "trade" | "transfer" | "chip";
            /**
             * Urgency
             * @enum {string}
             */
            urgency: "now" | "soon" | "later";
            /**
             * Key
             * @description Which decision this is — the hole it fills or the swap it makes — stable while the decision stays the same one, so a verdict finds its row again.
             * @default
             */
            key: string;
            /**
             * Title
             * @description The move, as an instruction: 'Start Jordyn Tyson over Chris Olave'.
             */
            title: string;
            /**
             * Reason
             * @description Why, in the league's own facts: 'Olave is ruled out. +11.2 proj pts'.
             */
            reason: string;
            /**
             * When
             * @description The deadline, as a label: 'before kickoff, Thu 22 Oct', 'week 8'. Empty when the platform publishes none — a guessed deadline is worse than no deadline.
             * @default
             */
            when: string;
            /** @description When the move locks, where the platform says to the minute: the earlier kickoff of the players it moves, a gameweek's deadline. None where it does not, and for a week still to come. */
            deadline: components["schemas"]["Deadline"] | null;
            /**
             * Player Id
             * @description The player the move turns on, to open their detail.
             * @default
             */
            player_id: string;
            /**
             * Replaces
             * @description The player the move takes out of the lineup, by id — empty where it fills an empty slot or moves nobody. With `player_id`, what the move does to a lineup.
             * @default
             */
            replaces: string;
            /**
             * Drop
             * @description For a pickup, who to release to make room, by id — empty where the roster has a spot open, or the move adds nobody.
             * @default
             */
            drop: string;
            /**
             * Pickup
             * @description For an add, what he is added for: 'streamer' (this week's games) or 'keeper' (the rest of the season). None for anything else, and where the league does not say.
             */
            pickup: ("streamer" | "keeper") | null;
            /** @description For an add of a player on waivers, when the claim clears and the games of his it misses. */
            claim: components["schemas"]["ClaimWindow"] | null;
            /**
             * Win Change
             * @description How much the move changes the chance of winning this week, from simulating the matchup — 0.028 for +2.8 points of probability.
             */
            win_change: number | null;
            /**
             * Swings
             * @description The categories this week's contest is won on that the move pushes your way, by the league's name for each: 'BLK', 'FT%'. Empty in a points week, and for a move made for the season.
             */
            swings: string[];
            /**
             * Costs
             * @description The categories this week's contest is won on that the move pushes the other way, as `swings` names them: what it gives up for them. Empty in a points week, and where it was not priced.
             */
            costs: string[];
            /**
             * Day
             * @description The day the move is made for, where a lineup is set day by day: a start's, an add's. None for one that holds whatever the day, and where lineups are set by the week.
             */
            day: string | null;
            /**
             * Evidence
             * @description What the move rests on beyond the projection, one line per player it involves — the matchup and the role behind the number. Empty where nothing has been played yet.
             */
            evidence: components["schemas"]["Stat"][];
            /**
             * Players
             * @description Who the move brings in and takes out, figure by figure, for a side-by-side reading. Empty where it moves one player or none: `evidence` says what it rests on then.
             */
            players: components["schemas"]["MovePlayer"][];
            /** @description The model's judgement, once a report has been run. None before, and for an item it skipped. */
            verdict: components["schemas"]["TaskVerdict"] | null;
            /**
             * Stale
             * @description Whether the item has changed since `verdict` was given: a verdict on last night's news.
             * @default false
             */
            stale: boolean;
            /** @description What the manager's own decisions make of the item. */
            mark: components["schemas"]["ItemMark"];
            /** @description What the move adds, in the league's own measure, where it is counted. None where it is not. */
            gain: components["schemas"]["Gain"] | null;
            /** @description For a start/sit, both players' weeks as the simulation played them, and whether the week's odds turned the start (`RangeCall.stance`). None where either is unranged, and for any other move. */
            ranges: components["schemas"]["RangeCall"] | null;
            /** @description `win_change` as it reads — '+2.8% to win', toned by its sign. Written where the week is presented, so a page and a terminal say it alike; None where unpriced. */
            chance: components["schemas"]["Stat"] | null;
            /**
             * Fingerprint
             * @description What this item currently says, so a verdict on an older version of it reads as stale.
             *
             *     Everything a judgement rested on and nothing it produced: the move,
             *     the reason, the deadline, the evidence and the figures compared — not the verdict itself.
             */
            readonly fingerprint: string;
        };
        /**
         * ActivityMove
         * @description One player a league move moved: who, and which way, for which team.
         */
        ActivityMove: {
            /**
             * Player Id
             * @description Identifier this platform uses for the player, so his page opens; empty for FAAB a trade moved.
             */
            player_id: string;
            /** Player */
            player: string;
            /**
             * Position
             * @default
             */
            position: string;
            /**
             * Team
             * @description His real-world club.
             * @default
             */
            team: string;
            /**
             * Change
             * @enum {string}
             */
            change: "added" | "dropped";
            /**
             * Manager
             * @description Whose roster gained or lost him: two in a trade.
             * @default
             */
            manager: string;
            /**
             * Team Id
             * @description The same team by the platform's identifier, as a table row carries it; empty where unknown.
             * @default
             */
            team_id: string;
        };
        /**
         * ActivityRow
         * @description One thing somebody in the league did.
         */
        ActivityRow: {
            /**
             * When
             * @description Already formatted; a raw epoch is not a date.
             * @default
             */
            when: string;
            /**
             * Who
             * @description The manager, not the roster id.
             * @default
             */
            who: string;
            /**
             * What
             * @description Add, drop, trade, waiver — in the platform's own vocabulary.
             */
            what: string;
            /**
             * Detail
             * @description The players involved.
             * @default
             */
            detail: string;
            /**
             * Is Mine
             * @default false
             */
            is_mine: boolean;
            /**
             * Is Opponent
             * @default false
             */
            is_opponent: boolean;
            /**
             * Moves
             * @description Each player it moved, for the move's own page. Empty where unknown.
             */
            moves: components["schemas"]["ActivityMove"][];
            /**
             * Bid
             * @description What a waiver claim was won with, already formatted; empty for none.
             * @default
             */
            bid: string;
            /**
             * Bid Value
             * @description A blind bid's winning amount as a whole number, $0 included, to count across moves; null for a move no bid decided.
             */
            bid_value: number | null;
            /**
             * At
             * @description When it happened, aware UTC, to measure time between moves; null where unknown.
             */
            at: string | null;
        };
        /**
         * BenchedStart
         * @description Starts or points your lineups left on the bench in one week, by one player.
         */
        BenchedStart: {
            /** Week */
            week: number;
            /** Player Id */
            player_id: string;
            /** Player */
            player: string;
            /**
             * Lost
             * @description What starting him would have added, counted in the season's `LineupEfficiency.unit`.
             */
            lost: number;
            /**
             * Times
             * @description How many of the week's lineups left him out when he would have added: nights, or one.
             * @default 1
             */
            times: number;
            /**
             * Day
             * @description The day it happened, where the lineup is set by day and it was one day.
             */
            day: string | null;
            /**
             * Armband
             * @description The captaincy, not a place in the lineup: `player` is who should have worn it.
             * @default false
             */
            armband: boolean;
            /**
             * Inferred
             * @description Who could start that week was inferred, not read: the platform kept no slots for it, and reading one the other way changes the best lineup.
             * @default false
             */
            inferred: boolean;
        };
        /**
         * BracketSpot
         * @description Where you stand in the league's playoff bracket in a week: the round, and what it holds in place of a
         *     settled opponent where it has none.
         */
        BracketSpot: {
            /**
             * Round
             * @description The round, as the league names it: 'Quarterfinals', 'Final, week 1 of 2'.
             */
            round: string;
            /**
             * Standing
             * @description playing a settled opponent; awaiting one another match still decides; pending while a match of your own decides where you play; bye, through without a match this round; out, in no match at all.
             * @enum {string}
             */
            standing: "playing" | "awaiting" | "pending" | "bye" | "out";
            /**
             * Consolation
             * @description Whether the match is the consolation bracket's.
             * @default false
             */
            consolation: boolean;
            /**
             * Note
             * @description What stands in for, or beside, the opponent: 'Bye', 'Winner of A vs B', '5th-place game'.
             * @default
             */
            note: string;
        };
        /**
         * Build
         * @description The categories given up: weighed at nought by every ranking that reads categories, the rest at one.
         */
        Build: {
            /**
             * Punted
             * @description The categories given up, by the league's name for each, in its order.
             */
            punted?: string[];
        };
        /**
         * BuildBuys
         * @description The trade a build points to: one of yours to sell for one of theirs, priced under it. Its own read, a trade
         *     search being seconds where the plan is not.
         */
        BuildBuys: {
            /**
             * Buys
             * @description At most one; none for no punt, nobody to sell, or no trade worth offering.
             */
            buys: components["schemas"]["BuildChange"][];
        };
        /**
         * BuildChange
         * @description One player a build moves: a free agent who climbs the wire under it, one of yours whose value it drops, or
         *     one of theirs a trade of him brings in.
         */
        BuildChange: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "add" | "sell" | "drop" | "buy";
            /** Player Id */
            player_id: string;
            /** Name */
            name: string;
            /**
             * Places
             * @description For an add, the places he climbs on the wire ranked by your needs.
             * @default 0
             */
            places: number;
            /**
             * Categories
             * @description For an add, the kept needs he helps, most first; to sell or drop, the punted categories his value rests on; to buy, the kept categories the trade lifts most.
             */
            categories: string[];
            /**
             * Team
             * @description For a buy, the team he would come from; empty otherwise.
             * @default
             */
            team: string;
            /**
             * Team Id
             * @description That team's id, whose roster a kept buy is checked against.
             * @default
             */
            team_id: string;
            /**
             * Gives
             * @description For a buy, who of yours the trade gives: the player to sell.
             * @default
             */
            gives: string;
        };
        /**
         * BuildFit
         * @description How well the roster as it stands fits one build: the categories it takes a week among those it keeps.
         */
        BuildFit: {
            /**
             * Punted
             * @description The categories the build gives up; none for no punt.
             */
            punted: string[];
            /**
             * Wins
             * @description Categories you expect to take a week among those kept.
             */
            wins: number;
            /**
             * Kept
             * @description The categories the build keeps: what `wins` is out of.
             */
            kept: number;
            /**
             * Rate
             * @description `wins` over `kept`: the share of the kept categories you take a week.
             */
            rate: number;
        };
        /**
         * BuildPlan
         * @description A category league's build: the one chosen, the builds the roster fits best, and what the chosen one changes.
         *
         *     Empty in a points league: no categories, no build.
         */
        BuildPlan: {
            /**
             * Categories
             * @description The league's categories, in its order: what a build can punt.
             */
            categories: string[];
            /** @description The build chosen for the league; none punted by default. */
            build: components["schemas"]["Build"];
            /**
             * Fits
             * @description The builds the roster fits best, best first.
             */
            fits: components["schemas"]["BuildFit"][];
            /**
             * Source
             * @description What the fits are read from.
             * @default forecast
             * @enum {string}
             */
            source: "forecast" | "season";
            /**
             * Changes
             * @description What the chosen build moves: adds first, then sells; none for no punt.
             */
            changes: components["schemas"]["BuildChange"][];
        };
        /**
         * Calibration
         * @description How the simulation's chances compared with what happened.
         */
        Calibration: {
            /** Matchups */
            matchups: number;
            /**
             * Brier
             * @description Mean squared error of the chances; 0 is perfect, 0.25 is a coin flip.
             */
            brier: number;
            /** Buckets */
            buckets: components["schemas"]["CalibrationBucket"][];
            /**
             * Drift
             * @description Whether the chances were about right overall, said too low or said too high; None before any.
             */
            readonly drift: ("right" | "low" | "high") | null;
        };
        /**
         * CalibrationBucket
         * @description Matchups the simulation gave a similar chance, and how often that side won.
         */
        CalibrationBucket: {
            /** Low */
            low: number;
            /** High */
            high: number;
            /** Matchups */
            matchups: number;
            /** Predicted */
            predicted: number;
            /** Won */
            won: number;
            /**
             * Drift
             * @description Whether this bucket's chances were about right, said too low or said too high.
             * @enum {string}
             */
            readonly drift: "right" | "low" | "high";
        };
        /**
         * CallGrade
         * @description One kind of call, counted: how many were made, how many can be read yet, how many went right.
         */
        CallGrade: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "streamer" | "trade" | "market";
            /** Made */
            made: number;
            /** Graded */
            graded: number;
            /** Hits */
            hits: number;
        };
        /**
         * Capabilities
         * @description What the app can do here, as opposed to what it knows how to do.
         */
        Capabilities: {
            /** Ai */
            ai: boolean;
            limits: components["schemas"]["Limits"];
        };
        /**
         * Capture
         * @description What one round of a browser sync hands over.
         */
        Capture: {
            profile: components["schemas"]["CapturedResponse"];
            /** Responses */
            responses: components["schemas"]["CapturedResponse"][];
        };
        /**
         * CapturePlan
         * @description What a browser should fetch next, given what the app already holds.
         *
         *     Planned again after each hand-over: what one response holds (a league's
         *     current week, its teams) decides what the next round asks for. A browser
         *     stops when a plan asks for nothing it has not already fetched.
         */
        CapturePlan: {
            /**
             * Base
             * @description The URL every step's path is fetched below, with the browser's session.
             */
            base: string;
            /**
             * Probe
             * @description Fetched first: anything but 200 means the browser is not signed in.
             */
            probe: string;
            /** Steps */
            steps: components["schemas"]["CaptureStep"][];
        };
        /**
         * CaptureReceipt
         * @description What one hand-over stored, and what it refused.
         */
        CaptureReceipt: {
            /** Stored */
            stored: number;
            /**
             * Leagues
             * @description Each league that had something stored, by key.
             */
            leagues: string[];
            /**
             * Errors
             * @description Each response refused, with why.
             */
            errors: string[];
        };
        /**
         * CaptureStatus
         * @description How fresh the capture is, for the page that offers the sync.
         */
        CaptureStatus: {
            /**
             * Active
             * @description Whether the app reads this platform from the capture rather than its API.
             */
            active: boolean;
            /** Synced At */
            synced_at: string | null;
            /**
             * Leagues
             * @description The leagues captured this season, by name.
             */
            leagues: string[];
            session: components["schemas"]["SessionStatus"] | null;
            /**
             * Renews
             * @description Whether the session cookie can be refreshed from the person's browser here.
             * @default false
             */
            renews: boolean;
            /**
             * Mode
             * @description The way the platform is read now: one of `methods`' `mode`.
             * @default
             */
            mode: string;
            /**
             * Methods
             * @description Each way the platform can be read, and how to set it up.
             */
            methods: components["schemas"]["SyncMethod"][];
        };
        /**
         * CaptureStep
         * @description One response the app wants a browser to fetch.
         */
        CaptureStep: {
            /**
             * Path
             * @description Below the plan's `base`, exactly as fetched and as handed back.
             */
            path: string;
            /**
             * League
             * @description The league it belongs to; empty for one about the account.
             * @default
             */
            league: string;
        };
        /**
         * CapturedResponse
         * @description One response a browser fetched: its body and nothing of the session that fetched it.
         */
        CapturedResponse: {
            /** Path */
            path: string;
            /** Status */
            status: number;
            /** Body */
            body: string;
        };
        /**
         * CategoryFit
         * @description What a trade does to one margin a categories week is won on, over the regular season left: how often you
         *     take it now, where that leaves it (`Contest`'s standings), and how far the trade moves it.
         */
        CategoryFit: {
            /**
             * Name
             * @description As the league abbreviates it: 'PTS', 'FG%'.
             */
            name: string;
            /**
             * Before
             * @description Your chance of taking it in a regular-season week left, without the trade.
             */
            before: number;
            /**
             * Standing
             * @description Where `before` leaves it: yours, either way, or theirs.
             * @enum {string}
             */
            standing: "safe" | "close" | "lost";
            /**
             * Change
             * @description That chance with the trade, less without it.
             */
            change: number;
        };
        /**
         * CategoryLine
         * @description One scoring category of a category league's week: each side's figure, and who leads it.
         */
        CategoryLine: {
            /**
             * Name
             * @description The category as the league abbreviates it: 'PTS', 'FG%'.
             */
            name: string;
            /**
             * Mine
             * @description Your side's figure, as the league prints it; empty before any is recorded.
             */
            mine: string;
            /**
             * Theirs
             * @description The other side's figure, the same way.
             */
            theirs: string;
            /**
             * Lead
             * @description Who is ahead in it, with the category's own direction read in (fewer turnovers wins). None where there is nothing yet to compare.
             */
            lead: ("mine" | "theirs" | "even") | null;
            /**
             * Win
             * @description Your chance of winning the category by the week's end; None where the week is not forecast.
             */
            win: number | null;
        };
        /**
         * CategoryProfile
         * @description Every settled week of your season against every category, and each category's record over them.
         *
         *     The evidence for a build: losing FG% five weeks in six is punting it by accident. Empty in a points league,
         *     and before any week is settled.
         */
        CategoryProfile: {
            /**
             * Weeks
             * @description Each settled week, in order.
             */
            weeks: components["schemas"]["ProfileWeek"][];
            /**
             * Totals
             * @description Each category over those weeks, in the league's order.
             */
            totals: components["schemas"]["CategoryRecord"][];
        };
        /**
         * CategoryRecord
         * @description One category over the season so far: the weeks you took it, lost it, and split it.
         */
        CategoryRecord: {
            /** Name */
            name: string;
            /** Won */
            won: number;
            /** Lost */
            lost: number;
            /** Tied */
            tied: number;
        };
        /**
         * ChatRequest
         * @description A question, and what was on screen when it was asked.
         */
        ChatRequest: {
            /** Message */
            message: string;
            /** On Screen */
            on_screen?: components["schemas"]["Subject"][];
        };
        /**
         * ClaimWindow
         * @description A player on waivers: claimed rather than added, so he is yours only once the claim clears.
         *
         *     Only a player a claim must wait on has one. A free agent added at once has
         *     none, and nor does a game with no waivers at all.
         */
        ClaimWindow: {
            /** Player Id */
            player_id: string;
            /**
             * Clears
             * Format: date
             * @description The day the claim goes through, on the league's clock: he can play from it.
             */
            clears: string;
            /**
             * Missed
             * @description His games before it clears: the ones a claim made now comes too late for.
             * @default 0
             */
            missed: number;
            /**
             * Plays Before
             * @description Whether he plays before the claim clears, so a claim misses at least one of his games.
             */
            readonly plays_before: boolean;
            /**
             * Label
             * @description 'Clears Wed 25 Nov', then '· misses 2 games' where it comes too late for some of his.
             */
            readonly label: string;
            /**
             * Tone
             * @description 'warning' where a claim misses some of his games; neutral where it clears in time for all of them.
             * @enum {string}
             */
            readonly tone: "neutral" | "good" | "warning";
        };
        /**
         * Competition
         * @description One registry entry as the picker sees it: who it is, what it can do, and whether it can be opened.
         */
        Competition: {
            /** Key */
            key: string;
            /** Sport */
            sport: string;
            /** Competition */
            competition: string;
            /** Platform */
            platform: string;
            /** Label */
            label: string;
            /** Name */
            name: string;
            /** Week Word */
            week_word: string;
            /** Judges Wire */
            judges_wire: boolean;
            /** Plans Weeks */
            plans_weeks: boolean;
            /** Plans Moves */
            plans_moves: boolean;
            /** Browses Weeks */
            browses_weeks: boolean;
            /** Browses Days */
            browses_days: boolean;
            /** Draws Grid */
            draws_grid: boolean;
            /** Finds Trades */
            finds_trades: boolean;
            /** Evaluates Offers */
            evaluates_offers: boolean;
            /** Counters Offers */
            counters_offers: boolean;
            /** Shops Players */
            shops_players: boolean;
            /** Logs Trades */
            logs_trades: boolean;
            /** Forecasts */
            forecasts: boolean;
            /** Grades Calls */
            grades_calls: boolean;
            /** Reads Luck */
            reads_luck: boolean;
            /** Reads Race */
            reads_race: boolean;
            /** Reads Needs */
            reads_needs: boolean;
            /** Profiles Managers */
            profiles_managers: boolean;
            /** Searches Players */
            searches_players: boolean;
            /** Reads Trends */
            reads_trends: boolean;
            /** Refreshes */
            refreshes: boolean;
            /** Dates Reads */
            dates_reads: boolean;
            /** Syncs */
            syncs: boolean;
            /** One Squad */
            one_squad: boolean;
            /** Configured */
            configured: boolean;
            /** Requires */
            requires: string;
            blocked: components["schemas"]["ErrorBody"] | null;
        };
        /**
         * Contest
         * @description The week as margins: one per category, or one of points, with the chance of winning and the moves that turn it.
         */
        Contest: {
            /**
             * Format
             * @enum {string}
             */
            format: "categories" | "points";
            /**
             * Win
             * @description Your chance of winning the week, a tie counting half.
             */
            win: number;
            /** @description How the week's margin falls: categories won less lost, or points for less points against. */
            margin: components["schemas"]["MarginRange"];
            /**
             * Lines
             * @description One per category, in the league's order; empty in a points week.
             */
            lines: components["schemas"]["ContestLine"][];
            /**
             * Moves
             * @description The moves on the to-do list that turn a margin, most first; empty where none does.
             */
            moves: components["schemas"]["ContestMove"][];
            /**
             * Games Mine
             * @description Games your lineup has still to play this period: the starts its slots can seat where lineups are set day by day (`Side.starts_left`), else its rows' `Spot.games_left`; None where unknown.
             */
            games_mine: number | null;
            /**
             * Games Theirs
             * @description Theirs, the same way.
             */
            games_theirs: number | null;
        };
        /**
         * ContestLine
         * @description One margin a categories week is won on: a category, both sides' figures now and by the period's end.
         */
        ContestLine: {
            /**
             * Name
             * @description As the league abbreviates it: 'PTS', 'FG%'.
             */
            name: string;
            /**
             * Mine
             * @description Your figure so far, as the league prints it; empty before any is recorded.
             */
            mine: string;
            /**
             * Theirs
             * @description Theirs, the same way.
             */
            theirs: string;
            /**
             * Projected Mine
             * @description Your median figure by the period's end, printed like `mine`; empty where unforecast.
             * @default
             */
            projected_mine: string;
            /**
             * Projected Theirs
             * @description Theirs, the same way.
             * @default
             */
            projected_theirs: string;
            /**
             * Win
             * @description Your chance of winning it by the period's end.
             */
            win: number;
            /**
             * Standing
             * @enum {string}
             */
            standing: "safe" | "close" | "lost";
            /**
             * Locked
             * @description Settled whatever the games left do: no move can turn it.
             */
            locked: boolean;
        };
        /**
         * ContestMove
         * @description One move on the to-do list, and the margins it turns your way.
         */
        ContestMove: {
            /**
             * Key
             * @description The to-do item's key.
             */
            key: string;
            /** Title */
            title: string;
            /**
             * Flips
             * @description The close categories it pushes your way, by the league's name; empty in a points week, where the one margin it moves is `win_change`.
             */
            flips: string[];
            /**
             * Costs
             * @description The categories it pushes the other way (`Action.costs`), by the league's name.
             */
            costs: string[];
            /**
             * Win Change
             * @description What it does to the chance of winning the week.
             */
            win_change: number | null;
            /**
             * Day
             * @description The day it is made for (`Action.day`); None for any.
             */
            day: string | null;
        };
        /**
         * Counter
         * @description A counter to an offer received: the trade priced, and why the other side might take it.
         */
        Counter: {
            idea: components["schemas"]["TradeIdea"];
            /**
             * Pitch
             * @description What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.
             */
            pitch: string[];
        };
        /**
         * Counters
         * @description The counters worth sending back, best first, priced as the trades worth offering are.
         */
        Counters: {
            /** Counters */
            counters: components["schemas"]["Counter"][];
            /**
             * Measure
             * @default points
             * @enum {string}
             */
            measure: "points" | "categories";
            /**
             * Ranked By
             * @default playoffs_change
             * @enum {string}
             */
            ranked_by: "playoffs_change" | "total";
            /**
             * Punted
             * @description The categories the league's build punts, which your side was measured without; none for no build.
             */
            punted: string[];
        };
        /**
         * DayRange
         * @description Which day of a week a page shows, where a lineup is set day by day, and the week's days to page through.
         */
        DayRange: {
            /**
             * Day
             * Format: date
             */
            day: string;
            /**
             * First
             * Format: date
             */
            first: string;
            /**
             * Last
             * Format: date
             */
            last: string;
            /**
             * Today
             * @description Today on the league's clock, where it falls inside the week; None elsewhere.
             */
            today: string | null;
        };
        /**
         * Deadline
         * @description When a to-do item stops being possible, and what locks then.
         *
         *     An instant rather than a label (`Action.when`), so items from different
         *     leagues can be put in one order and a page can count down to it. Set only
         *     where the platform publishes the moment: a guessed lock is worse than none.
         */
        Deadline: {
            /**
             * At
             * Format: date-time
             * @description When it locks, aware UTC; a page shows it in the viewer's own zone.
             */
            at: string;
            /**
             * Locks
             * @description What locks then, as the league words it: 'kickoff', 'tip-off', 'GW14 deadline'.
             */
            locks: string;
        };
        /**
         * ErrorBody
         * @description A failure as every inbound adapter reports it: what went wrong, which condition, and what can be done.
         */
        ErrorBody: {
            /** Detail */
            detail: string;
            /**
             * Code
             * @enum {string}
             */
            code: "error" | "platform_unavailable" | "capture_required" | "session_expired" | "unknown_competition" | "not_configured" | "unsupported" | "subject_gone" | "item_decision" | "ai_unavailable" | "ai_key_invalid" | "ai_quota" | "ai_failed" | "login_required" | "access_not_approved" | "chat_expired" | "not_found" | "invalid_request" | "unknown_setting" | "settings_unwritable" | "trading_closed" | "cache_unwritable" | "platform_error";
            remedy: components["schemas"]["Remedy"] | null;
        };
        /**
         * ExpectedReturn
         * @description A hurt player's estimated return, with who estimated it, how firmly, and when.
         *
         *     An estimate rather than a fact: the day is the source's, a report's own word
         *     can leave it open ('day-to-day', 'no timetable'), and an old estimate is
         *     worth less than a fresh one. All of that travels with the day, so nobody
         *     reads '~12 Dec' as settled.
         */
        ExpectedReturn: {
            /**
             * Day
             * @description The day the source expects him back; null where it gives none.
             */
            day: string | null;
            /**
             * Firm
             * @description Whether the source stands by the day: false with no day, or where its latest word leaves it open.
             * @default false
             */
            firm: boolean;
            /**
             * Source
             * @description Who estimated it, by name: 'ESPN', 'FPL'.
             */
            source: string;
            /**
             * Status
             * @description The source's own status for him: 'Out', 'Injured Reserve'.
             * @default
             */
            status: string;
            /**
             * Word
             * @description The source's latest word on him, as written.
             * @default
             */
            word: string;
            /**
             * As Of
             * @description The day the source last said it; null where it is undated.
             */
            as_of: string | null;
            /**
             * Url
             * @description Where the word comes from, to open; empty where none.
             * @default
             */
            url: string;
        };
        /**
         * FixtureRun
         * @description One player's matches over the weeks ahead, with why the row is worth a look.
         */
        FixtureRun: {
            /** Player Id */
            player_id: string;
            /** Player */
            player: string;
            /**
             * Detail
             * @description Position and club: 'MID · LIV'.
             * @default
             */
            detail: string;
            /**
             * Weeks
             * @description One per week the grid covers, in order, a blank included.
             */
            weeks: components["schemas"]["FixtureWeek"][];
            /**
             * Flags
             * @description What earns the row its place, in words: 'blank GW14', 'double GW15', '3 hard', 'injured'.
             */
            flags: string[];
        };
        /**
         * FixtureWeek
         * @description One week of a player's run: no match is a blank, two a double.
         */
        FixtureWeek: {
            /** Week */
            week: number;
            /** Games */
            games: components["schemas"]["Opposition"][];
        };
        /**
         * Freshness
         * @description How current one league's reads are, for the banner every page carries.
         */
        Freshness: {
            /** @description How the platform is read, and whether it last answered. */
            session: components["schemas"]["Access"];
            /** As Of */
            as_of: string | null;
            /** Synced At */
            synced_at: string | null;
            /**
             * Stale
             * @description How many of the league's reads stand on a copy held past the time it stays fresh.
             * @default 0
             */
            stale: number;
            /**
             * Stale Reads
             * @description What those stale reads are, by kind, the oldest first.
             */
            stale_reads: components["schemas"]["StaleRead"][];
            /**
             * Sync Due
             * @description Whether the person has to sync: read from their browser, there has been none, or the last is older than syncs are set to be apart. Never where the server brings the platform up to date itself.
             * @default false
             */
            sync_due: boolean;
            /**
             * Renews
             * @description Whether the session cookie can be refreshed from the person's browser here.
             * @default false
             */
            renews: boolean;
            /**
             * Syncs
             * @description Whether the server can fetch what is stale now, on request (`POST /api/platforms/{platform}/sync`), rather than only drop what it keeps.
             * @default false
             */
            syncs: boolean;
        };
        /**
         * Gain
         * @description What a move adds, as a figure rather than a sentence: what a to-do row shows beside it, and what a points
         *     week's list sums.
         */
        Gain: {
            /**
             * Value
             * @description What the move adds, net of anything it costs, counted in `unit`.
             */
            value: number;
            /**
             * Unit
             * @description What it is counted in, as the league says it: 'pts', 'fpts', 'value'.
             */
            unit: string;
            /**
             * Over
             * @description What it is counted over, where that is not the week being played: 'GW15-18', 'a game'. Empty for the week.
             * @default
             */
            over: string;
        };
        /**
         * GradedCall
         * @description One call the manager acted on, and whether it went the way it was made for.
         */
        GradedCall: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "streamer" | "trade" | "market";
            /**
             * Title
             * @description As it was listed: 'Add Ware, drop Clarke'; a trade's sides: 'Kyrie → Ware'.
             */
            title: string;
            /**
             * Week
             * @description The round it was made in, where the league numbers them.
             */
            week: number | null;
            /**
             * At
             * Format: date-time
             * @description When it was made, aware UTC.
             */
            at: string;
            /**
             * Hit
             * @description A streamer: whether a category it was added for was won — the week, where a week is won on points. A trade: whether you are ahead since. None until that can be read.
             */
            hit: boolean | null;
            /**
             * Categories
             * @description A streamer's categories it was added for that were won.
             */
            categories: string[];
            /**
             * Since
             * @description A trade's net since: what you got less what you gave, in `measure`.
             */
            since: number | null;
            /**
             * Measure
             * @description What a trade's net counts: points, or value.
             */
            measure: ("points" | "value") | null;
        };
        /**
         * GridFigure
         * @description A per-club figure the grid carries, as a column.
         */
        GridFigure: {
            /**
             * Label
             * @description The column heading: 'B2B', 'Σ'.
             */
            label: string;
            /**
             * Hint
             * @description What it counts, said on hover.
             */
            hint: string;
            /**
             * Lower Is Better
             * @description Whether fewer is what a manager wants.
             * @default false
             */
            lower_is_better: boolean;
        };
        /**
         * GridGame
         * @description One game a club plays in one period.
         */
        GridGame: {
            /**
             * Opponent
             * @description The club it faces, as the grid's rows abbreviate clubs.
             */
            opponent: string;
            /** Home */
            home: boolean;
            /**
             * Strength
             * @description How hard the opponent is: against every position (empty `position`), and against each where read.
             */
            strength: components["schemas"]["GridStrength"][];
        };
        /**
         * GridPeriod
         * @description One period a lineup is set for: a day, a week, a gameweek.
         */
        GridPeriod: {
            /**
             * Key
             * @description Identifies it: an ISO day, a week's number.
             */
            key: string;
            /**
             * Label
             * @description Its column heading, short: 'Mon 30', 'W15', 'GW16'.
             */
            label: string;
            /**
             * Title
             * @description Its full name, where the heading shortens it: 'Mon 30 Nov'.
             * @default
             */
            title: string;
            /**
             * Mark
             * @description What the league marks it as, in a word: 'playoffs'. Empty for an ordinary period.
             * @default
             */
            mark: string;
            /**
             * Off
             * @description Fewer clubs play in it than in the grid's median period: a gap to stream into.
             * @default false
             */
            off: boolean;
            /**
             * Yours
             * @description The games your lineup can start in it, where lineups are set by the period.
             */
            yours: number | null;
            /**
             * Theirs
             * @description Your opponent's, counted the same way.
             */
            theirs: number | null;
            /**
             * Open
             * @description Slots your lineup leaves empty in it, where a pickup's game would start; None where not counted.
             */
            open: number | null;
            /**
             * Fits
             * @description The positions a pickup could start at in it: each a slot left open can take. Empty where none.
             */
            fits: string[];
            /**
             * Facing
             * @description Your fantasy opponent in it, where the league's schedule says; empty where not.
             * @default
             */
            facing: string;
            /**
             * Against
             * @description That opponent's rostered players on each club, by club; empty where `facing` is.
             */
            against: {
                [key: string]: number;
            };
        };
        /**
         * GridRow
         * @description One club across the grid's periods.
         */
        GridRow: {
            /** Club */
            club: string;
            /**
             * Yours
             * @description Your rostered players on it.
             * @default 0
             */
            yours: number;
            /**
             * Theirs
             * @description Your opponent's rostered players on it.
             * @default 0
             */
            theirs: number;
            /**
             * Games
             * @description Its games in each of the grid's periods, in order: none a bye or blank, two a double.
             */
            games: components["schemas"]["GridGame"][][];
            /**
             * Figures
             * @description Its value for each of the grid's `figures`, by the figure's label.
             */
            figures: {
                [key: string]: number;
            };
            /** @description Its run through the marked periods in a word ('easy', 'hard', 'mixed'), toned; None unmarked. */
            run: components["schemas"]["Stat"] | null;
        };
        /**
         * GridStrength
         * @description How hard one opponent is to face, against one position or against every one at once.
         */
        GridStrength: {
            /**
             * Position
             * @description The position it is read against; empty for every one at once.
             * @default
             */
            position: string;
            /**
             * Rank
             * @description Lower is easier: 1 the softest defense, or the platform's own lowest difficulty.
             */
            rank: number;
            /**
             * Scale
             * @description The rank's hardest: the number of defenses ranked, or the platform's top rating.
             */
            scale: number;
            /**
             * Detail
             * @description The rank in words, for a reader: '4th-most to RBs (24.1 a game)'.
             * @default
             */
            detail: string;
            /**
             * Tone
             * @description Good in the easiest quarter of the scale, warning in the hardest.
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
        };
        /**
         * Headline
         * @description The newest story about a player: what it says, where to read it, and when, so its age reads.
         */
        Headline: {
            /** Text */
            text: string;
            /**
             * Url
             * @default
             */
            url: string;
            /**
             * Published
             * Format: date-time
             * @description When it was published, aware UTC.
             */
            published: string;
        };
        /**
         * Inbox
         * @description Every league's items due this week, soonest lock first, where you stand in each, and what could not be read.
         */
        Inbox: {
            /** Items */
            items: components["schemas"]["InboxItem"][];
            /** Leagues */
            leagues: components["schemas"]["LeagueStatus"][];
            /** Failures */
            failures: components["schemas"]["InboxFailure"][];
        };
        /**
         * InboxFailure
         * @description A league, or a whole competition, the inbox could not read, reported as any failure is.
         */
        InboxFailure: {
            /** Key */
            key: string;
            /**
             * League Id
             * @description Empty where the competition's leagues could not be listed.
             * @default
             */
            league_id: string;
            /**
             * League
             * @default
             */
            league: string;
            error: components["schemas"]["ErrorBody"];
        };
        /**
         * InboxItem
         * @description One league's to-do item, with the league it belongs to, so a page can open it there.
         */
        InboxItem: {
            /**
             * Key
             * @description The competition's registry key: 'nfl-sleeper'.
             */
            key: string;
            /** League Id */
            league_id: string;
            /**
             * League
             * @description The league's name, as its own platform calls it.
             */
            league: string;
            action: components["schemas"]["Action"];
        };
        /**
         * InjuryCost
         * @description What players out hurt cost your weeks: each at his usual game, in the place of whoever started instead.
         */
        InjuryCost: {
            /**
             * Unit
             * @enum {string}
             */
            unit: "pts" | "cats";
            /**
             * Weeks
             * @description How many weeks it counts: those you played somebody in.
             */
            weeks: number;
            /**
             * Lost
             * @description What a healthy roster would have added a week, on average: points, or categories won net.
             */
            lost: number;
            /**
             * Flipped
             * @description The weeks a healthy roster would have turned: the result, better.
             */
            flipped: components["schemas"]["LineupCost"][];
            /**
             * Absences
             * @description Who was out, the most games a healthy lineup would have started first.
             */
            absences: components["schemas"]["Absence"][];
        };
        /**
         * ItemDecision
         * @description One decision about one to-do item, as the page sends it.
         */
        ItemDecision: {
            /** Key */
            key: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "dismiss" | "snooze" | "restore";
            /**
             * Fingerprint
             * @description For dismiss: the item as it read when dismissed.
             * @default
             */
            fingerprint?: string;
            /**
             * Until
             * @description For snooze: when it comes back, with its offset.
             */
            until?: string | null;
        };
        /**
         * ItemMark
         * @description What the manager's decisions make of one to-do item as it reads now.
         */
        ItemMark: {
            /**
             * Hidden
             * @description Hidden by the manager's own decision: dismissed, or snoozed for now.
             */
            hidden: ("dismissed" | "snoozed") | null;
            /**
             * Snoozed Until
             * @description When a snooze runs out.
             */
            snoozed_until: string | null;
            /**
             * Resurfaced
             * @description Whether a dismissed item has changed since, and so is back.
             * @default false
             */
            resurfaced: boolean;
        };
        /**
         * JudgeRequest
         * @description The free agents on screen to judge, best first.
         */
        JudgeRequest: {
            /** Player Ids */
            player_ids: string[];
        };
        /**
         * Judgment
         * @description A league's kept judgment of its week, as the week page reads it back.
         */
        Judgment: {
            answer: components["schemas"]["ScoutReport"];
            /**
             * Inputs
             * @description A digest of what the answer was given; a fresh ask compares against it.
             */
            inputs: string;
            /**
             * Answered At
             * Format: date-time
             */
            answered_at: string;
            /**
             * Due
             * @description Whether the week has moved on far enough to judge it again unasked: the to-do list holds an item this judgment never saw or has lost one it judged — a new week, or a list now empty — or what it was given has changed and it is over twelve hours old.
             * @default false
             */
            due: boolean;
            /**
             * Stale
             * @description Whether it judged another version of the to-do list than the one now: an item added, gone or reworded since (`Action.fingerprint`). Its suggestions are then about a list that no longer exists.
             * @default false
             */
            stale: boolean;
        };
        /**
         * KeptForecast
         * @description One week's chance as first forecast, kept so the week's result can be read against it — or, `replayed`,
         *     the week rebuilt as it stood before it began and simulated after the fact.
         */
        KeptForecast: {
            /** Week */
            week: number;
            /**
             * Win
             * @description The chance of winning the week, a tie counting half.
             */
            win: number;
            /**
             * Categories
             * @description Each category's chance, in a week won on categories; empty otherwise.
             */
            categories: {
                [key: string]: number;
            };
            /**
             * At
             * Format: date-time
             * @description When it was forecast, aware UTC.
             */
            at: string;
            /**
             * Result
             * @description 1 won, 0 lost, a half drawn; None until settled.
             */
            result: number | null;
            /**
             * Category Results
             * @description Each category's result the same way, once settled; empty otherwise.
             */
            category_results: {
                [key: string]: number;
            };
            /**
             * Begun
             * @description Whether any of the week had been played when it was forecast: a chance priced on part of the week already in. None where that was not noted.
             */
            begun: boolean | null;
            /**
             * Replayed
             * @description A hindcast, not the call as made: the week rebuilt as it stood before it began, from what was known then, and simulated after the fact.
             * @default false
             */
            replayed: boolean;
        };
        /**
         * KeptVerdict
         * @description The call on an offer when it was evaluated, kept so the trade it became can be read against it.
         */
        KeptVerdict: {
            /** Team Id */
            team_id: string;
            /** Giving Ids */
            giving_ids: string[];
            /** Receiving Ids */
            receiving_ids: string[];
            /**
             * Call
             * @enum {string}
             */
            call: "accept" | "close" | "decline";
            /**
             * Playoffs Change
             * @description What it did to your playoff chance, as priced then.
             */
            playoffs_change: number;
            /**
             * Total
             * @description Your expected gain over the rest of the season, as priced then.
             */
            total: number;
            /**
             * Measure
             * @default points
             * @enum {string}
             */
            measure: "points" | "categories";
            /**
             * At
             * Format: date-time
             * @description When it was evaluated, in UTC.
             */
            at: string;
        };
        /**
         * LeaguePin
         * @description Pin a league, or take its pin off.
         */
        LeaguePin: {
            /**
             * Key
             * @description The competition's registry key: 'nba-yahoo'.
             */
            key: string;
            /** League Id */
            league_id: string;
            /** Pinned */
            pinned: boolean;
        };
        /**
         * LeagueRef
         * @description A league the user is in, in whatever platform the competition uses.
         */
        LeagueRef: {
            /** League Id */
            league_id: string;
            /** Name */
            name: string;
            /**
             * Detail
             * @default
             */
            detail: string;
            /**
             * Url
             * @default
             */
            url: string;
            /**
             * Public
             * @default false
             */
            public: boolean;
        };
        /**
         * LeagueSchedule
         * @description The league beyond this week: where the season goes, and where you sit.
         *
         *     Every section is optional because the platforms genuinely differ — a
         *     classic FPL league has a table and no head-to-head season, and FPL has no
         *     transaction feed at all. An empty section renders as nothing rather than as
         *     an empty promise.
         */
        LeagueSchedule: {
            /**
             * Headline
             * @description Your season in figures: record, place, points, playoff chance.
             */
            headline: components["schemas"]["Stat"][];
            /** Season */
            season: components["schemas"]["ScheduleRow"][];
            /** Standings */
            standings: components["schemas"]["StandingRow"][];
            /** Matches */
            matches: components["schemas"]["Match"][];
            /** Activity */
            activity: components["schemas"]["ActivityRow"][];
        };
        /**
         * LeagueStatus
         * @description Where the manager stands in one league, in a line: what the league switcher says beside its name.
         */
        LeagueStatus: {
            /**
             * Key
             * @description The competition's registry key: 'nfl-sleeper'.
             */
            key: string;
            /** League Id */
            league_id: string;
            /**
             * League
             * @description The league's name, as its own platform calls it.
             */
            league: string;
            /**
             * Record
             * @description Your season record, in the league's own terms; empty where it keeps none.
             * @default
             */
            record: string;
            /**
             * Win
             * @description Your chance of winning this week; None where it is not forecast.
             */
            win: number | null;
            /**
             * Detail
             * @description What the league lists beside its name: format, rank, team count.
             * @default
             */
            detail: string;
            /**
             * Url
             * @description The league on its own platform; empty where it has no page.
             * @default
             */
            url: string;
            /**
             * Public
             * @description Open to anybody, played among strangers.
             * @default false
             */
            public: boolean;
            /**
             * Pinned
             * @description Pinned by the manager, to head every list of leagues.
             * @default false
             */
            pinned: boolean;
            /**
             * Window
             * @description The week being played, as its page heads it: 'Week 7 · Dec 1-7'.
             * @default
             */
            window: string;
            /**
             * Opponent
             * @description Who you play this week; empty where nobody is.
             * @default
             */
            opponent: string;
            /**
             * Race
             * @description Your playoff race in a line, where this week's results can settle it: 'You clinch with a win'.
             * @default
             */
            race: string;
            /**
             * Budget
             * @description What is left of the moves the league rations; empty where it rations none.
             */
            budget: components["schemas"]["MoveBudget"][];
            /** @description The week's best add, as its to-do list ranks them: who comes in, who goes, what he adds and whether he streams or is kept. None where the league offers no add this week. */
            stream: components["schemas"]["Action"] | null;
        };
        /**
         * Limits
         * @description The engines' own bounds, sent so the page can say them rather than restate them.
         */
        Limits: {
            /**
             * Judged
             * @description How many free agents one judging asks about: a screen's worth of the best.
             */
            judged: number;
        };
        /**
         * LineupCost
         * @description One week a different roster changed — the best lineups, or a healthy one: the categories it would have won,
         *     or the result.
         */
        LineupCost: {
            /** Week */
            week: number;
            /**
             * Was
             * @enum {string}
             */
            was: "win" | "loss" | "tie";
            /**
             * Could
             * @description The week's result with the other roster.
             * @enum {string}
             */
            could: "win" | "loss" | "tie";
            /**
             * Categories
             * @description The categories the other roster would have won that yours did not.
             */
            categories: string[];
            /**
             * Inferred
             * @description Whether any of the week's best lineups is inferred (`BenchedStart.inferred`).
             * @default false
             */
            inferred: boolean;
        };
        /**
         * LineupDay
         * @description One day of a week where lineups are set a day at a time: how many games each side's lineup can start on it.
         */
        LineupDay: {
            /**
             * Label
             * @description The day, already formatted, as the games' own labels give it.
             */
            label: string;
            /**
             * Day
             * Format: date
             * @description The day itself, so two days can be told apart as consecutive.
             */
            day: string;
            /**
             * Games
             * @description Real games that day; 0 for a day inside the week with none.
             * @default 0
             */
            games: number;
            /**
             * Yours
             * @description Your players who can play that day — none in an injured slot or ruled out for it — as many as your lineup's slots seat.
             */
            yours: number;
            /**
             * Theirs
             * @description Your opponent's, counted the same way.
             */
            theirs: number;
        };
        /**
         * LineupEfficiency
         * @description What your lineups got against the best they could have been.
         */
        LineupEfficiency: {
            /**
             * Unit
             * @enum {string}
             */
            unit: "starts" | "pts";
            /** Scored */
            scored: number;
            /** Best */
            best: number;
            /**
             * Share
             * @description `scored` over `best`, 0 to 1; None where the best scored nothing.
             */
            share: number | null;
            /**
             * Categories
             * @description Categories the best lineups would have won over the season that yours did not, net of any they would have lost; None where weeks are won on points or cannot be re-scored.
             */
            categories: number | null;
        };
        /**
         * LoggedMove
         * @description A to-do item the manager acted on, kept as it read when suggested, with what has happened since.
         *
         *     Pending until the league shows it made — the player in, the other out — then dated and kept for the season.
         */
        LoggedMove: {
            /**
             * Key
             * @description The to-do item's key: which decision it was.
             */
            key: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "lineup" | "waiver" | "trade" | "transfer" | "chip";
            /** Title */
            title: string;
            /**
             * Reason
             * @description Why, as the item said it the last time it was listed.
             */
            reason: string;
            /** @description The model's call on it then, where it made one. */
            verdict: components["schemas"]["TaskVerdict"] | null;
            /**
             * Win Change
             * @description What it did to the week's chance then, where priced.
             */
            win_change: number | null;
            /**
             * Pickup
             * @description For an add, what he was added for: streamer or keeper.
             */
            pickup: ("streamer" | "keeper") | null;
            /**
             * Swings
             * @description The categories the week is won on that it was to push your way.
             */
            swings: string[];
            /**
             * Into
             * @description Who it starts or adds.
             */
            into: components["schemas"]["MovedPlayer"][];
            /**
             * Out
             * @description Who it benches, drops or sells.
             */
            out: components["schemas"]["MovedPlayer"][];
            /**
             * Suggested At
             * Format: date-time
             * @description When it was first listed, aware UTC.
             */
            suggested_at: string;
            /**
             * Made At
             * @description When the league was first seen with it made; None while pending.
             */
            made_at: string | null;
            /**
             * Week
             * @description The round it was made in, where the league numbers them.
             */
            week: number | null;
            /**
             * Outcome
             * @description What each player it moved has scored since, in the league's own scoring, in then out: '38.4 pts in 3 games'. Empty where the competition cannot say, and until anything is played.
             */
            outcome: components["schemas"]["Stat"][];
        };
        /**
         * LoggedTrade
         * @description One trade you made: when, with whom, each side since, and the call on it where it was evaluated first.
         */
        LoggedTrade: {
            /**
             * When
             * Format: date-time
             * @description When it went through, in UTC.
             */
            when: string;
            /** Team Id */
            team_id: string;
            /**
             * Team
             * @description The other side, as the league names it.
             */
            team: string;
            gave: components["schemas"]["TradedSide"];
            got: components["schemas"]["TradedSide"];
            /** @description The call when it was evaluated as an offer; None where it never was. */
            verdict: components["schemas"]["KeptVerdict"] | null;
        };
        /**
         * LoginState
         * @description Where a platform's login handshake has got to.
         */
        LoginState: {
            /**
             * Status
             * @enum {string}
             */
            status: "idle" | "running" | "ok" | "failed";
            /**
             * Detail
             * @default
             */
            detail: string;
        };
        /**
         * ManagerProfile
         * @description One manager's season of moves, and the style it reads as.
         */
        ManagerProfile: {
            /** Team */
            team: string;
            /**
             * Team Id
             * @description The team by the platform's identifier, which a table row or a drawer's owner joins on.
             * @default
             */
            team_id: string;
            /**
             * Is Mine
             * @default false
             */
            is_mine: boolean;
            /**
             * Trades
             * @description Trades completed this season.
             */
            trades: number;
            /**
             * Adds
             * @description Players added off the wire — free-agent adds, waiver claims, transfers in.
             */
            adds: number;
            /** Adds Per Week */
            adds_per_week: number;
            /**
             * Days Between Adds
             * @description The mean days between one add and his next; null with fewer than two dated adds.
             */
            days_between_adds: number | null;
            /**
             * Style
             * @enum {string}
             */
            style: "dealer" | "streamer" | "holder";
            /**
             * Partners
             * @description Whom he has traded with, most trades first.
             */
            partners: components["schemas"]["TradePartner"][];
        };
        /**
         * ManagerProfiles
         * @description Every manager's profile, and the league's own thresholds that sort them into a style.
         */
        ManagerProfiles: {
            /**
             * Profiles
             * @description Every team, most trades first.
             */
            profiles: components["schemas"]["ManagerProfile"][];
            /**
             * Weeks
             * @description The weeks the profiles are counted over.
             */
            weeks: number;
            /**
             * Dealer Trades
             * @description The fewest trades that read as a dealer here: the league's top quarter by trades, and never one.
             */
            dealer_trades: number;
            /**
             * Streamer Adds
             * @description Adds a week a streamer is above: the league's median manager's. At or under it, a holder.
             */
            streamer_adds: number;
            /**
             * Beat Share
             * @description The share of past winning bids a suggested bid is set to beat.
             */
            beat_share: number;
            /**
             * Bids
             * @description By position, most bids first, where the league's waivers go to blind bids; empty where none do.
             */
            bids: components["schemas"]["PositionBids"][];
        };
        /**
         * MarginRange
         * @description How the margin falls across the simulated weeks: positive is a win.
         */
        MarginRange: {
            /**
             * Low
             * @description Tenth percentile: four weeks in five end above it.
             */
            low: number;
            /** Median */
            median: number;
            /**
             * High
             * @description Ninetieth percentile: four weeks in five end below it.
             */
            high: number;
        };
        /**
         * MarketRead
         * @description The call on a player's price, with the figures it rests on, a game in his league's scoring.
         *
         *     Never projections alone: his recent games against his season and the
         *     season before, and whether his role is one a teammate's return ends.
         */
        MarketRead: {
            /**
             * Call
             * @enum {string}
             */
            call: "sell_high" | "hold" | "buy_low";
            /**
             * Recent
             * @description What he gave a game over his last few games.
             */
            recent: number;
            /**
             * Season
             * @description What he gave a game this season.
             */
            season: number;
            /**
             * Prior
             * @description What he gave a game last season; null where unread.
             */
            prior: number | null;
            /**
             * Inflated
             * @description Whether his role is one he has only while a teammate is out, with a return dated.
             * @default false
             */
            inflated: boolean;
            /**
             * Measure
             * @description What the figures count, a game: 'pts', 'value'.
             */
            measure: string;
            /**
             * Trend
             * @description Which way his last few games run against his season, by the call's own margin.
             * @default flat
             * @enum {string}
             */
            trend: "up" | "down" | "flat";
            /**
             * Strong
             * @description Whether the call is one to act on rather than a lean: a run twice the margin a call needs, or a dated role and a hot run agreeing. A roster flags only these.
             * @default false
             */
            strong: boolean;
            /**
             * Trading
             * @description Whether the league takes trades now; while it does not, the call is said as form (`FORM_WORDS`).
             * @default true
             */
            trading: boolean;
            /**
             * Label
             * @description The call in words: 'Sell high', or while trades are closed his form: 'Peaking'.
             */
            readonly label: string;
            /**
             * Reasons
             * @description The figures behind the call: '24.1 pts lately · 18.0 season · 17.2 last season · role ends when a
             *     teammate returns'.
             */
            readonly reasons: string;
        };
        /**
         * Match
         * @description One real-world game behind a fantasy week.
         *
         *     Distinct from a fantasy fixture: this is two actual clubs, on a date, and
         *     it is what a projection is a projection *about*.
         */
        Match: {
            /**
             * Label
             * @description When it kicks off, already formatted.
             * @default
             */
            label: string;
            /** Home */
            home: string;
            /** Away */
            away: string;
            /**
             * Detail
             * @description Difficulty, status, or whatever that competition reads off a fixture.
             * @default
             */
            detail: string;
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
            /**
             * Home Score
             * @description Points on the board once it has kicked off.
             */
            home_score: number | null;
            /** Away Score */
            away_score: number | null;
            /**
             * Kickoff
             * @description When it starts, in UTC, for the page to show in the viewer's own zone.
             */
            kickoff: string | null;
            /**
             * Yours
             * @description Your players in this game, starters first. Empty where you have none.
             */
            yours: components["schemas"]["PlayerRef"][];
            /**
             * Theirs
             * @description Your opponent's players in this game, starters first; empty where none.
             */
            theirs: components["schemas"]["PlayerRef"][];
        };
        /**
         * Move
         * @description One recommended action on one player, as the model judged it.
         *
         *     How the model is asked to fill each field is `MoveAnswer`'s, in
         *     `application/formats.py`; this is what a report keeps and a page shows.
         */
        Move: {
            /**
             * Action
             * @enum {string}
             */
            action: "ADD" | "DROP" | "START" | "BENCH" | "TRANSFER" | "CAPTAIN" | "MONITOR";
            /** Player */
            player: string;
            /** Position */
            position: string;
            /** Team */
            team: string;
            /** Metric */
            metric: string;
            /** Rationale */
            rationale: string;
            /**
             * Replaces
             * @default
             */
            replaces: string;
            /**
             * Replaces Rationale
             * @default
             */
            replaces_rationale: string;
            /**
             * Title
             * @description The move as an instruction, the way a to-do item words its own: 'Add Warren, drop Johnson'.
             *
             *     Written here, once, so a page and a terminal phrase a move alike.
             */
            readonly title: string;
        };
        /**
         * MoveBudget
         * @description One thing a league rations moves by, as it stands for the manager this period.
         *
         *     A league can ration by more than one at once — a weekly add limit beside a
         *     waiver budget, a waiver order beside either — so a competition answers with
         *     each it has, never a blend of them.
         */
        MoveBudget: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "adds" | "faab" | "priority" | "transfers" | "chips";
            /**
             * Amount
             * @description Adds left this period; FAAB dollars left; free transfers banked; for priority, the manager's place in the waiver order, 1 claiming first.
             */
            amount: number;
            /**
             * Limit
             * @description Adds a period allows, where the kind has a cap; None where the league names none.
             */
            limit: number | null;
            /**
             * Hit
             * @description Points each move past `amount` costs, as FPL charges 4; 0 where a move past it is refused instead.
             * @default 0
             */
            hit: number;
            /**
             * Chip
             * @description For transfers: the chip played on this period that makes its moves free and unlimited, as FPL's Wildcard or Free Hit; `amount` is then what is banked for after it, and `hit` is 0.
             */
            chip: string | null;
            /**
             * Chips
             * @description For chips: each one still to play, by name.
             */
            chips: string[];
            /**
             * Label
             * @description '2 of 3 adds left', '$37 FAAB', 'Waiver #4', '1 FT, next −4', 'Wildcard: unlimited FT',
             *     'Chips: Free Hit, Bench Boost': the budget as a page and a terminal say it.
             */
            readonly label: string;
            /**
             * Tone
             * @description 'warning' once a rationed move is spent — no adds, no budget, the next transfer a hit; 'good' while a
             *     chip makes every transfer free; else neutral.
             * @enum {string}
             */
            readonly tone: "neutral" | "good" | "warning";
        };
        /**
         * MovePlan
         * @description The moves worth making over the periods ahead: the best schedule, making them all now, and the runners-up.
         */
        MovePlan: {
            /**
             * Span
             * @description The periods covered: 'GW15–18'. Empty once none are left.
             * @default
             */
            span: string;
            best: components["schemas"]["PlanOption"];
            /** @description Every move made in the first period and no boost: what 'transfer now' gains. */
            now: components["schemas"]["PlanOption"] | null;
            /**
             * Alternatives
             * @description The next best schedules, best first.
             */
            alternatives: components["schemas"]["PlanOption"][];
            /** Budget */
            budget: components["schemas"]["MoveBudget"][];
            /** @description The moves the plan was rationed by (`PlanInputs.allowance`): transfers, or adds. */
            allowance: components["schemas"]["MoveBudget"] | null;
            /**
             * Unit
             * @description What `expected` and `gain` count, as the page says it: 'pts', 'value'.
             * @default pts
             */
            unit: string;
            /**
             * Funds
             * @description Money in the bank, as the league says it; empty where moves cost none.
             * @default
             */
            funds: string;
        };
        /**
         * MovePlayer
         * @description One player a to-do item moves, with the figures it is weighed on.
         *
         *     Every player on an item carries the same rows in the same order, so the
         *     player coming in and the one going out read side by side as data — never
         *     parsed out of a sentence.
         */
        MovePlayer: {
            /**
             * Side
             * @description Whether the move brings him in or takes him out.
             * @enum {string}
             */
            side: "in" | "out";
            /** Player Id */
            player_id: string;
            /** Name */
            name: string;
            /**
             * Position
             * @default
             */
            position: string;
            /**
             * Team
             * @description His real-world club.
             * @default
             */
            team: string;
            /**
             * Held
             * @enum {string}
             */
            held: "starter" | "bench" | "reserve" | "free agent" | "waivers" | "market";
            /**
             * Figures
             * @description The rows he is compared on, labelled alike for every player on the item; '—' where he has none.
             */
            figures: components["schemas"]["Stat"][];
            /**
             * As Of
             * @description When the platform printed what `figures` read, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null where every one was read fresh.
             */
            as_of: string | null;
        };
        /**
         * MovedPlayer
         * @description One player a move brought in or took out.
         */
        MovedPlayer: {
            /** Player Id */
            player_id: string;
            /**
             * Name
             * @description As the league named him when the move was seen; empty where unknown.
             * @default
             */
            name: string;
        };
        /**
         * Offer
         * @description A trade somebody offered you, by player id: who you would give, who you would get, and from whom.
         */
        Offer: {
            /**
             * Team Id
             * @description The team offering it.
             */
            team_id: string;
            /**
             * Giving Ids
             * @description Your players it asks for.
             */
            giving_ids: string[];
            /**
             * Receiving Ids
             * @description Their players it gives you.
             */
            receiving_ids: string[];
        };
        /**
         * OfferVerdict
         * @description An offer priced as a trade worth offering is: what it does to your playoff race and your weeks, and the call.
         */
        OfferVerdict: {
            /**
             * Call
             * @enum {string}
             */
            call: "accept" | "close" | "decline";
            /** @description The offer priced: its figures for you and for them. */
            idea: components["schemas"]["TradeIdea"];
            /**
             * Measure
             * @default points
             * @enum {string}
             */
            measure: "points" | "categories";
            /**
             * Decided By
             * @description The figure the call reads: your playoff chance, or once that is safe, your expected points over the rest of the season.
             * @default playoffs_change
             * @enum {string}
             */
            decided_by: "playoffs_change" | "total";
            /**
             * Fit
             * @description Each category a week is won on, weakest first, as the offer moves your chance of taking it; empty in a points league.
             */
            fit: components["schemas"]["CategoryFit"][];
            /**
             * Untouchable
             * @description Players it asks for whom you marked untouchable, by name.
             */
            untouchable: string[];
            /**
             * Punted
             * @description The categories the league's build punts, which your side was measured without; none for no build.
             */
            punted: string[];
        };
        /**
         * Opportunity
         * @description One share of the game, over his last few games beside his season.
         */
        Opportunity: {
            /**
             * Label
             * @description What it counts, short: 'Min', 'Snap %', 'xGI/90'.
             */
            label: string;
            /** Recent */
            recent: number;
            /** Season */
            season: number;
            /**
             * Way
             * @enum {string}
             */
            way: "up" | "down" | "flat";
            /**
             * Percent
             * @description Whether the figures are shares of one, shown as percentages.
             * @default false
             */
            percent: boolean;
            /**
             * Run
             * @description Each recent game's figure, oldest first: the row's sparkline.
             */
            run: number[];
        };
        /**
         * Opposition
         * @description One match a club plays in a week to come, as a fixture grid cell reads it.
         */
        Opposition: {
            /**
             * Opponent
             * @description The club faced, as a table spells it: 'ARS'.
             */
            opponent: string;
            /** Home */
            home: boolean;
            /**
             * Difficulty
             * @description The league's own 1-5 rating of the match for the club facing it; 5 hardest.
             */
            difficulty: number;
        };
        /**
         * Outlook
         * @description The next few weeks for your roster, soonest first, each measured against the same usual week.
         */
        Outlook: {
            /**
             * Usual
             * @description What your best lineup projects in a typical one of these weeks. None once none are left.
             */
            usual: number | null;
            /**
             * Measure
             * @description What a week's `points` count: projected points, or the games the daily lineups can start where a week is won on how many games are played.
             * @default proj
             * @enum {string}
             */
            measure: "proj" | "games";
            /** Weeks */
            weeks: components["schemas"]["WeekAhead"][];
            /**
             * Run Weeks
             * @description The weeks a fixture grid covers, soonest first — where the competition projects its weeks ahead as fixtures rather than as lineups. Empty otherwise.
             */
            run_weeks: number[];
            /**
             * Runs
             * @description The players whose run has something to act on — a blank, a double, a hard stretch, a doubt.
             */
            runs: components["schemas"]["FixtureRun"][];
            /**
             * Clear
             * @description Players on the roster whose run has nothing to flag, left off `runs`.
             * @default 0
             */
            clear: number;
            /**
             * Warnings
             * @description Each week a blank or a double lands on the roster, naming who: 'GW14' — '3 blank: Saka, Rice, Raya'.
             */
            warnings: components["schemas"]["Stat"][];
        };
        /**
         * PinnedLeague
         * @description A league the manager pinned to head every list of leagues, by competition and id.
         */
        PinnedLeague: {
            /**
             * Key
             * @description The competition's registry key: 'nba-yahoo'.
             */
            key: string;
            /** League Id */
            league_id: string;
        };
        /**
         * PinnedLeagues
         * @description Every league pinned, in the order pinned.
         */
        PinnedLeagues: {
            /** Leagues */
            leagues: components["schemas"]["PinnedLeague"][];
        };
        /**
         * PlanMove
         * @description One move: who comes in and who goes.
         */
        PlanMove: {
            /** Move Id */
            move_id: string;
            /**
             * Title
             * @description 'Wirtz for Cherki': who comes in, for whom.
             */
            title: string;
            /** Add Id */
            add_id: string;
            /** Add Name */
            add_name: string;
            /** Drop Id */
            drop_id: string;
            /** Drop Name */
            drop_name: string;
        };
        /**
         * PlanOption
         * @description One schedule of moves over the periods, and what it gains over making none.
         */
        PlanOption: {
            /** Steps */
            steps: components["schemas"]["PlanStep"][];
            /**
             * Gain
             * @description Points over the periods beyond the roster as it stands, hits off.
             * @default 0
             */
            gain: number;
        };
        /**
         * PlanStep
         * @description One period of a plan: the moves made in it, the allowance spent, the boost played, and what it expects.
         */
        PlanStep: {
            /** Period */
            period: number;
            /** Label */
            label: string;
            /** Moves */
            moves: components["schemas"]["PlanMove"][];
            /**
             * Free
             * @description Free moves going into it.
             */
            free: number;
            /**
             * Hits
             * @description What the moves past the free ones cost, in points.
             * @default 0
             */
            hits: number;
            /**
             * Boost
             * @description The boost played on it: 'Bench Boost'; empty for none.
             * @default
             */
            boost: string;
            /**
             * Expected
             * @description What the period expects with the plan as made so far, hits taken off.
             */
            expected: number;
            /**
             * Rolled
             * @description Whether a free move was kept for later: none made, one there to make, no boost, and free moves that carry over (`MoveRenewal.rolls`).
             * @default false
             */
            rolled: boolean;
        };
        /**
         * PlannedMove
         * @description A move kept for its day, by the id it is removed with.
         */
        PlannedMove: {
            /**
             * Day
             * Format: date
             * @description The day to make it: a day on the league's calendar, not an instant.
             */
            day: string;
            /**
             * Drop Id
             * @description Who to let go, by the platform's id; empty where nobody goes.
             * @default
             */
            drop_id: string;
            /**
             * Drop Name
             * @default
             */
            drop_name: string;
            /**
             * Add Id
             * @description Who to bring in, by the platform's id; empty where nobody comes.
             * @default
             */
            add_id: string;
            /**
             * Add Name
             * @default
             */
            add_name: string;
            /**
             * Returning
             * @description Whose return the day waits on, by name: 'Dennis Schröder'. Empty for a plain date.
             * @default
             */
            returning: string;
            /** Move Id */
            move_id: string;
            /**
             * Void
             * @description Why it can no longer be made as planned, read against the rosters each time it is listed: 'Austin Reaves is no longer on your roster'. Empty while it can, and once done; never kept.
             * @default
             */
            void: string;
            /**
             * Done
             * @description The day it was seen made — from the decision log, or by the rosters on or after its day; null while it is not. Never kept.
             */
            done: string | null;
        };
        /**
         * PlannedMoveDraft
         * @description A move to make on a day to come, as the page sends it: who goes, who comes, and why then.
         */
        PlannedMoveDraft: {
            /**
             * Day
             * Format: date
             * @description The day to make it: a day on the league's calendar, not an instant.
             */
            day: string;
            /**
             * Drop Id
             * @description Who to let go, by the platform's id; empty where nobody goes.
             * @default
             */
            drop_id?: string;
            /**
             * Drop Name
             * @default
             */
            drop_name?: string;
            /**
             * Add Id
             * @description Who to bring in, by the platform's id; empty where nobody comes.
             * @default
             */
            add_id?: string;
            /**
             * Add Name
             * @default
             */
            add_name?: string;
            /**
             * Returning
             * @description Whose return the day waits on, by name: 'Dennis Schröder'. Empty for a plain date.
             * @default
             */
            returning?: string;
        };
        /**
         * PlayerCall
         * @description The model's call on one available player, shown on his row.
         *
         *     What the model writes is `CallAnswer`, in `application/formats.py`; the
         *     engine adds when it was made and whether it still stands.
         */
        PlayerCall: {
            /** Player Id */
            player_id: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "ADD" | "WATCH" | "PASS";
            /**
             * Drop
             * @default
             */
            drop: string;
            /** Reason */
            reason: string;
            /**
             * Judged At
             * @description When the call was made.
             */
            judged_at: string | null;
            /**
             * Stale
             * @description Whether the player's situation has changed since the call.
             * @default false
             */
            stale: boolean;
        };
        /**
         * PlayerCard
         * @description A player as a row in a roster table.
         *
         *     `columns` is the competition's own vocabulary — the Premier League sends
         *     Price and xPts, the NFL sends Slot — so a client renders whatever keys
         *     arrive rather than being taught each one. What sits beside it is what a
         *     table needs and a column should not be: an identifier to open, and whether
         *     he will play.
         */
        PlayerCard: {
            /** Player Id */
            player_id: string;
            /**
             * Club
             * @description His club, abbreviated as the platform does, whatever a column calls it: what a club filter reads.
             * @default
             */
            club: string;
            /** Columns */
            columns: {
                [key: string]: string;
            };
            /**
             * Values
             * @description The number behind a formatted column, for the columns that have one — 'Price' reads '£15.5m' and sorts as 15.5. Sorting the string instead puts £9.0m above £15.5m, and parsing it back means teaching every client each competition's units.
             */
            values: {
                [key: string]: number;
            };
            /**
             * Ruled Out
             * @description Whether his status means he will not play, rather than that he might not — decided by the provider, which knows its platform's words for it.
             * @default false
             */
            ruled_out: boolean;
            /**
             * Notes
             * @description A cell's fuller reading, by column, where the cell abbreviates it — 'Bowers Q' reads 'Without Brock Bowers (TE, Q): 6.10/game in 3 games · 8.60 with'. Shown as its tooltip.
             */
            notes: {
                [key: string]: string;
            };
            /**
             * Tones
             * @description A cell's tone, by column, where it has one other than neutral — an Opponent cell good against a soft defense. The cell's text says the same, for anyone who cannot see the color.
             */
            tones: {
                [key: string]: "neutral" | "good" | "warning";
            };
            /**
             * Lineup
             * @description Where his manager's lineup has him: starting, on the bench, or in a reserve slot (IR, IL) that costs no roster spot. Null off a roster, or where the platform does not say.
             */
            lineup: ("starter" | "bench" | "reserve") | null;
            /**
             * Folded
             * @description Columns a compact table may tuck behind a toggle: the per-stat figures a headline column already weighs, such as a category league's nine categories beside its Value. Empty where every column leads.
             */
            folded: string[];
            /**
             * Folded Over
             * @description What the `folded` figures cover, as a heading says it: 'Last 30 days, a game'. Their window differs from the drawer's season line, so a table says which it shows. Empty where nothing is folded.
             * @default
             */
            folded_over: string;
            /** @description When he is due back, as the injury source estimates it; null for a player it does not list as hurt. */
            expected_return: components["schemas"]["ExpectedReturn"] | null;
            /** @description Whether his price is one to sell high, hold or buy low, and the figures it rests on; null where too few games are read. */
            market: components["schemas"]["MarketRead"] | null;
            /** @description The teammate his numbers hang on most, where one is hurt or lately sat out: his row's chip. */
            dependence: components["schemas"]["RoleDependence"] | null;
            /**
             * Dependences
             * @description Every teammate his numbers hang on, `dependence` first: what a calendar of returns lists him under.
             */
            dependences: components["schemas"]["RoleDependence"][];
            /**
             * Pickup
             * @description On the wire: whether an add of him would be a streamer or a keeper, by the rule the to-do list's pickups follow (`pickups.term`); null off the wire, or where his value cannot be read.
             */
            pickup: ("streamer" | "keeper") | null;
            /** @description On the wire: when a claim on him clears and the games it misses, where he is on waivers. */
            claim: components["schemas"]["ClaimWindow"] | null;
            /** @description On the wire, where a week is one game or a gameweek's fixtures: whether he plays and what he is projected for — 'vs BUF' and '12.4 proj', 'Bye', 'Double' and '9.2 xP' — toned warning where he plays nothing and good for a double. Null where the competition says it in its columns (games left, value) instead. */
            this_week: components["schemas"]["Stat"] | null;
            /**
             * Standing
             * @description On the wire and on a roster: how far he sits from the week's pool in each category the league scores, in the pool's spread and signed so more helps — a percentage by its impact on a team's rate (his rate's gap to the pool's, times his attempts a game), so a high rate on few shots does not outrank a good one on many. Empty where the competition reads none; a ranking by your needs then reads the column's own figure.
             */
            standing: {
                [key: string]: number;
            };
            /**
             * Helps
             * @description On a wire ranked by your needs ('needs'): the categories, or positions, you are short of that he gives more of than the rest of it, most first. Empty otherwise.
             */
            helps: string[];
            /**
             * As Of
             * @description When the platform printed the figures on this row, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null for a row read fresh.
             */
            as_of: string | null;
            /** @description On the wire: his week's floor, median and ceiling, started at his best, as the week's simulation played it. Null where the page was not simulated, or he could not start. */
            range: components["schemas"]["ScoreRange"] | null;
            /**
             * Roles
             * @description The columns a table renders as more than text, by what they hold — so no client matches names.
             */
            readonly roles: {
                [key: string]: "player" | "status" | "slot" | "opponent" | "market" | "games" | "value";
            };
        };
        /**
         * PlayerComparison
         * @description Players side by side: who each is, and the figures they share on one grid.
         */
        PlayerComparison: {
            /**
             * Players
             * @description Each player's header, in the order asked: name, club, the one figure, owner. No groups or tables.
             */
            players: components["schemas"]["PlayerDetail"][];
            /**
             * Tables
             * @description One per heading the measures came under — 'Week 11', 'Projected line', '2026 season' — each a row per measure and a column per player, in the order of `players`.
             */
            tables: components["schemas"]["StatTable"][];
        };
        /**
         * PlayerDetail
         * @description Everything worth knowing about one player, on demand.
         *
         *     Fetched when someone asks rather than carried by every row: the interesting
         *     numbers differ per competition and there are a dozen of them, which is a table
         *     nobody can read attached to a payload nobody needs.
         */
        PlayerDetail: {
            /** Player Id */
            player_id: string;
            /** Name */
            name: string;
            /** Position */
            position: string;
            /**
             * Team
             * @description The club as a table spells it: 'DET', 'TOT'.
             */
            team: string;
            /**
             * Team Name
             * @description The same club in full — 'Detroit Lions', 'Tottenham Hotspur'. A drawer has room for the name a person would say, where a column has room for three letters. Empty falls back to `team` rather than leaving the line blank.
             * @default
             */
            team_name: string;
            /**
             * Team Logo Url
             * @description The club's crest on the platform's own CDN, or empty where it has none.
             * @default
             */
            team_logo_url: string;
            /**
             * Headline
             * @description The one figure this player is judged on, bare — '22.3', not '22.3 proj pts'. Empty when there is none, which is not the same as zero.
             * @default
             */
            headline: string;
            /**
             * Headline Label
             * @description What that figure is: 'projected this week', 'xPts this week'. When `headline` is empty this stands alone and says why there is no figure, so it reads as a sentence rather than as a number that failed to arrive.
             * @default
             */
            headline_label: string;
            /**
             * Note
             * @description Injury or availability news, in words — 'Out', 'Questionable', FPL's own sentence — never a platform's bare code, which alone in a header reads as a figure ('O' as zero).
             * @default
             */
            note: string;
            /**
             * Note Date
             * @description The day `note` was published or last updated, as '22 Nov', so an old note reads as old; empty where its source gives no time.
             * @default
             */
            note_date: string;
            /**
             * Url
             * @description This player on the platform's own site, where one exists.
             * @default
             */
            url: string;
            /**
             * Image Url
             * @description Portrait on the platform's own CDN, or empty where that competition has none. A URL rather than bytes: it is the client that has a cache for it.
             * @default
             */
            image_url: string;
            /** @description When he is due back, as the injury source estimates it; null for a player it does not list as hurt. */
            expected_return: components["schemas"]["ExpectedReturn"] | null;
            /**
             * Dependences
             * @description Each teammate his numbers hang on, the one that matters most first; empty where none is hurt or out.
             */
            dependences: components["schemas"]["RoleDependence"][];
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
            /**
             * Rank
             * @description Where he ranks at his position this season: 'WR12'. Empty before he has played.
             * @default
             */
            rank: string;
            /**
             * Track Record
             * @description Each projection source's recent record on him, where past projections were kept: empty otherwise.
             */
            track_record: components["schemas"]["ProjectionRecord"][];
            /** @description The call on his price, as his roster row makes it; null for a player nobody holds or too few games. */
            market: components["schemas"]["MarketRead"] | null;
            /**
             * Available
             * @description Whether nobody in this league holds him, so he can be added or claimed; false where unknown.
             * @default false
             */
            available: boolean;
            /**
             * Owner
             * @description Whose roster he is on in this league — a team's name, or 'Free agent'. Empty where the league has no such thing, as in FPL, where any number of managers can hold one player.
             * @default
             */
            owner: string;
            /**
             * Owner Id
             * @description The team holding him by the platform's identifier, as a table row carries it; empty for nobody's or where unknown.
             * @default
             */
            owner_id: string;
            /** @description His club's schedule over the league's playoff periods left; None where none is left or read. */
            playoff_run: components["schemas"]["PlayoffRun"] | null;
            /**
             * Tabs
             * @description The drawer's tabs in the order shown, by the names its groups and tables carry. Empty is one page of everything, in the order sent.
             */
            tabs: string[];
            /** Groups */
            groups: components["schemas"]["StatGroup"][];
            /**
             * Tables
             * @description Comparisons across periods, which a list of groups cannot show.
             */
            tables: components["schemas"]["StatTable"][];
            /**
             * Moves
             * @description Each league move he was part of, oldest first, as the league's activity shows it.
             */
            moves: components["schemas"]["ActivityRow"][];
            /**
             * Moves Tab
             * @description Which tab his moves sit in, by name; empty for the first.
             * @default
             */
            moves_tab: string;
            /** @description His newest headline, shown under the verdict; null where none was read here. Where his news is a deferred tab, that tab's answer carries it. */
            latest: components["schemas"]["Headline"] | null;
            /**
             * News Tab
             * @description Which tab his news sits in, by name; empty where he has no news tab.
             * @default
             */
            news_tab: string;
            /**
             * Deferred
             * @description Tabs whose sections are read only when opened, each from the player's tab route: they cost a request the rest of the drawer does not. Offered whether or not they turn out to hold anything.
             */
            deferred: string[];
        };
        /**
         * PlayerPage
         * @description One window onto a player list, and how much there is to page through.
         */
        PlayerPage: {
            /** Players */
            players: components["schemas"]["PlayerCard"][];
            /**
             * Total
             * @description Rows matching the filters, before the window.
             * @default 0
             */
            total: number;
            /**
             * Offset
             * @default 0
             */
            offset: number;
            /**
             * Limit
             * @description The window's size, which the next page steps by.
             * @default 50
             */
            limit: number;
            /**
             * Positions
             * @description Every position in the unfiltered pool, so a filter can be offered without guessing.
             */
            positions: string[];
            /**
             * Views
             * @description Other lists of the pool the competition offers, by name: 'Trending', 'IR'. Empty where none.
             */
            views: string[];
            /**
             * Hints
             * @description What a column measures, by its heading, where the heading alone would mislead: said on hover.
             */
            hints: {
                [key: string]: string;
            };
            /**
             * Budget
             * @description What the league rations adding one of them by, as it stands: empty where it rations nothing.
             */
            budget: components["schemas"]["MoveBudget"][];
            /**
             * Watchable
             * @description Whether these are players nobody holds, each of whom can be starred to watch for a role opening.
             * @default false
             */
            watchable: boolean;
            /**
             * Picks
             * @description On a wire ranked by your needs ('needs'): the to-do list's adds, in its order, whose players lead the page — each with the drop it makes. Empty otherwise.
             */
            picks: components["schemas"]["Action"][];
            /**
             * Punted
             * @description The categories the league's build punts, which a wire ranked by your needs leaves out of them.
             */
            punted: string[];
        };
        /**
         * PlayerRef
         * @description A player found by name, enough to tell him from another and to open him.
         */
        PlayerRef: {
            /** Player Id */
            player_id: string;
            /** Name */
            name: string;
            /**
             * Detail
             * @description Position, club and owner: 'WR · DAL · Rival'.
             * @default
             */
            detail: string;
        };
        /**
         * PlayoffPeriod
         * @description One of the league's playoff periods still to play, for one player: his club's games in it and how soft.
         */
        PlayoffPeriod: {
            /**
             * Label
             * @description The period as the league names it: 'W15'.
             */
            label: string;
            /**
             * Games
             * @description His club's games in it; nought is a bye.
             */
            games: number;
            /**
             * Detail
             * @description Whom they are against and how soft: '@ KC, 3rd-toughest'.
             * @default
             */
            detail: string;
        };
        /**
         * PlayoffRace
         * @description Every team's playoff race this week, in table order.
         */
        PlayoffRace: {
            /** Week */
            week: number;
            /** Spots */
            spots: number;
            /**
             * Byes
             * @default 0
             */
            byes: number;
            /**
             * Tiebreak
             * @description What settles a level record, as the league names it: 'points'.
             */
            tiebreak: string;
            /**
             * Final
             * @description Whether this is the regular season's last week.
             */
            final: boolean;
            /**
             * With Win
             * @description Your playoff chance if you win this week, from the simulation; None without one.
             */
            with_win: number | null;
            /**
             * With Loss
             * @description The same if you lose.
             */
            with_loss: number | null;
            /** Teams */
            teams: components["schemas"]["RaceTeam"][];
        };
        /**
         * PlayoffRun
         * @description One player's schedule over the league's playoff periods still to play: what a stash or a trade is for.
         */
        PlayoffRun: {
            /**
             * Periods
             * @description Each playoff period left, soonest first.
             */
            periods: components["schemas"]["PlayoffPeriod"][];
            /**
             * Games
             * @description His club's games over them.
             */
            games: number;
            /**
             * Strength
             * @description Those games against the usual run, each weighed by its opponent's softness at his position: 1 is a typical club's run, 1.1 a tenth more — more games, softer ones, or both.
             */
            strength: number;
            /**
             * Summary
             * @description The run in a cell: '11 games · 9th-easiest', '9th-easiest · W15 bye'.
             */
            summary: string;
        };
        /**
         * PositionBids
         * @description The winning blind bids on players of one position, and the bid that beats most of them.
         */
        PositionBids: {
            /** Position */
            position: string;
            /**
             * Bids
             * @description Winning bids on record at this position.
             */
            bids: number;
            /** Median */
            median: number;
            /** Top */
            top: number;
            /**
             * Suggested
             * @description The least whole bid above the league's `ManagerProfiles.beat_share` of past winning bids at this position, or across every position where it has too few of its own (`pooled`).
             */
            suggested: number;
            /**
             * Beats
             * @description The share of past winning bids the suggestion is above, 0 to 1.
             */
            beats: number;
            /**
             * Pooled
             * @description Whether the suggestion is read from every position's bids, this one having too few.
             * @default false
             */
            pooled: boolean;
        };
        /**
         * PositionGroup
         * @description A lineup slot that takes several positions but not every one, as the league's slots read: G for PG and SG.
         */
        PositionGroup: {
            /**
             * Label
             * @description The slot, as the league names it.
             */
            label: string;
            /**
             * Positions
             * @description The positions it takes, in the order a filter offers them.
             */
            positions: string[];
        };
        /**
         * ProfileWeek
         * @description One settled week of your season, category by category.
         */
        ProfileWeek: {
            /** Week */
            week: number;
            /**
             * Label
             * @description What the league calls the week: 'Week 3'.
             */
            label: string;
            /**
             * Results
             * @description How each category ended for you, by name, in the league's order.
             */
            results: {
                [key: string]: "won" | "lost" | "drawn";
            };
        };
        /**
         * ProjectionErrors
         * @description How a league's projection source has fared on your players since its projections were kept.
         */
        ProjectionErrors: {
            /**
             * Source
             * @description Whose projections they are: 'Sleeper'.
             */
            source: string;
            /** Games */
            games: number;
            /**
             * Positions
             * @description By position, furthest miss first.
             */
            positions: components["schemas"]["ProjectionMiss"][];
            /**
             * Players
             * @description By player, furthest lean either way first.
             */
            players: components["schemas"]["ProjectionMiss"][];
        };
        /**
         * ProjectionMiss
         * @description How far a projection source missed over a set of games: one position's, or one player's.
         */
        ProjectionMiss: {
            /**
             * Label
             * @description The position, or the player's name.
             */
            label: string;
            /**
             * Player Id
             * @description The player's id, for a player's row; empty for a position's.
             * @default
             */
            player_id: string;
            /** Games */
            games: number;
            /**
             * Miss
             * @description The mean of how far each game fell from its projection, in the league's scoring.
             */
            miss: number;
            /**
             * Lean
             * @description Scored over projected, less one: +0.12 where games ran 12% over the projection.
             */
            lean: number;
        };
        /**
         * ProjectionRecord
         * @description How one source's projections of a player held up over his recent games: what his projection is read with.
         */
        ProjectionRecord: {
            /**
             * Source
             * @description Whose projections: 'Sleeper'.
             */
            source: string;
            /**
             * Games
             * @description His recent games the source projected, the record is read over.
             */
            games: number;
            /**
             * Miss
             * @description How far his score fell from the projection, either way, a game: in points.
             */
            miss: number;
            /**
             * Lean
             * @description His points over those games against what was projected, less one: +0.12 ran 12% over.
             */
            lean: number;
        };
        /**
         * RaceCondition
         * @description This week's results that settle it, all of them together; none where nothing this week can stop it.
         */
        RaceCondition: {
            /** Results */
            results: components["schemas"]["RaceResult"][];
            /**
             * Tiebreak
             * @description Whether it then holds only on the tiebreak: level on record with a rival, settled by `tiebreak`.
             * @default false
             */
            tiebreak: boolean;
            /**
             * Chance
             * @description How often the season's simulation has this week go this way; None where none ran.
             */
            chance: number | null;
        };
        /**
         * RaceResult
         * @description One head-to-head this week going one way, said from one side: 'Hoops losing'.
         */
        RaceResult: {
            /** Team Id */
            team_id: string;
            /** Team */
            team: string;
            /**
             * Wins
             * @description Whether the side named wins it; false where it loses.
             */
            wins: boolean;
            /**
             * Mine
             * @description Whether the side named is the team the scenario is for.
             * @default false
             */
            mine: boolean;
        };
        /**
         * RaceScenario
         * @description One way one team's race can be settled this week: any of its conditions does it.
         */
        RaceScenario: {
            /**
             * Target
             * @enum {string}
             */
            target: "playoffs" | "bye" | "first";
            /**
             * Way
             * @enum {string}
             */
            way: "clinches" | "eliminated";
            /**
             * Conditions
             * @description Any one settles it; a condition with no results already has.
             */
            conditions: components["schemas"]["RaceCondition"][];
            /**
             * Said
             * @description It in words, every condition: 'Clinches a bye with a win, or ...'.
             * @default
             */
            said: string;
            /**
             * Chance
             * @description How often the season's simulation settles it this week; None where none ran.
             */
            chance: number | null;
        };
        /**
         * RaceTeam
         * @description One team's race: where it stands for each place, and the line that says it.
         */
        RaceTeam: {
            /** Team Id */
            team_id: string;
            /** Name */
            name: string;
            /** Record */
            record: string;
            /**
             * Mine
             * @default false
             */
            mine: boolean;
            /**
             * Line
             * @description The race in a line: 'Clinches with a win, or a loss and Hoops losing'.
             */
            line: string;
            /**
             * Live
             * @description Whether this week's results can settle anything for it not settled already.
             */
            live: boolean;
            /**
             * Status
             * @description Where its playoff place stands: clinched, out, live this week, or open.
             * @enum {string}
             */
            status: "clinched" | "eliminated" | "live" | "open";
            /**
             * Playoffs
             * @description Its chance of a playoff place, from the season's simulation; None where none ran.
             */
            playoffs: number | null;
            /**
             * Scenarios
             * @description Every place it can clinch or lose this week, or already has: playoffs first.
             */
            scenarios: components["schemas"]["RaceScenario"][];
        };
        /**
         * RangeCall
         * @description A start/sit read by both players' ranges: who starts, who sits, and whether the odds turned it.
         */
        RangeCall: {
            start: components["schemas"]["ScoreRange"];
            sit: components["schemas"]["ScoreRange"];
            /**
             * Stance
             * @description Set where the start has the lower median and is still the better start for the week's odds: `chase` (behind, the higher ceiling) or `protect` (ahead, the higher floor). None otherwise.
             */
            stance: ("chase" | "protect") | null;
            /**
             * Category
             * @description In a week won on categories, the close category you trail in that the start chases with the higher ceiling in it (`contest.chased`); `start` and `sit` are then each one's range in it. Empty otherwise.
             * @default
             */
            category: string;
        };
        /**
         * Refreshed
         * @description What a refresh dropped.
         */
        Refreshed: {
            /**
             * Dropped
             * @description How many kept platform reads went, to be asked for again on the next page.
             */
            dropped: number;
        };
        /**
         * Remedy
         * @description The one thing worth offering for a failure.
         */
        Remedy: {
            /**
             * Action
             * @description What the page offers: start the platform login, renew its session from the browser, open Settings, ask again, or follow `url` off the app.
             * @enum {string}
             */
            action: "authorize" | "renew" | "settings" | "retry" | "link";
            /**
             * Label
             * @description The control's words: 'Apply for API access'.
             */
            label: string;
            /**
             * Url
             * @description Where a link goes; empty for every other action.
             * @default
             */
            url: string;
            /**
             * Platform
             * @description Whose login an authorize starts, or whose session a renew: 'yahoo'; empty otherwise.
             * @default
             */
            platform: string;
            /**
             * Command
             * @description What a terminal does instead, or empty where it has nothing to run.
             * @default
             */
            command: string;
        };
        /**
         * RenewedSession
         * @description A platform's session credential, replaced with the one the person's browser holds now. Never the value itself.
         */
        RenewedSession: {
            /**
             * Cookies
             * @description How many of the browser's cookies the platform's requests now carry.
             */
            cookies: number;
            /**
             * Changed
             * @description Whether they differ from the ones set before.
             */
            changed: boolean;
        };
        /**
         * RoleDependence
         * @description How a player's numbers move with teammates, read off the games they missed against the games they played.
         *
         *     A backup is picked up the day the starter ahead of him gets hurt; the
         *     season already says whether the starter's work became his. This is that
         *     reading, typed: who, which way, the figures on each side and the games each
         *     rests on, and when the teammates are due back.
         */
        RoleDependence: {
            /**
             * Direction
             * @enum {string}
             */
            direction: "boosted" | "behind" | "leans";
            /**
             * Teammates
             * @description Who missed the same games together: usually one.
             */
            teammates: components["schemas"]["RoleTeammate"][];
            /**
             * Back
             * @description Whether the teammates are due to play, so the figure beside them is the one that counts.
             */
            back: boolean;
            /**
             * Measure
             * @description What the figures count, a game: 'pts', 'fpts', 'PTS'.
             */
            measure: string;
            /**
             * Without
             * @description His figure a game without them; null where none is read.
             */
            without: number | null;
            /**
             * Games
             * @description His games without them.
             * @default 0
             */
            games: number;
            /**
             * Alongside
             * @description His figure a game beside them; null where too few.
             */
            alongside: number | null;
            /**
             * Alongside Games
             * @default 0
             */
            alongside_games: number;
            /**
             * Label
             * @description The reading's heading: 'Without Brock Bowers (TE, O)'.
             */
            label: string;
            /**
             * Figures
             * @description Both sides as read, the one that counts first: '6.10/game in 3 games · 8.60 with'.
             */
            figures: string;
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
        };
        /**
         * RoleTeammate
         * @description A teammate a player's role hangs on, and whether and when he plays.
         */
        RoleTeammate: {
            /** Name */
            name: string;
            /**
             * Player Id
             * @description His id on the league's platform, where he is one of its players; empty otherwise.
             * @default
             */
            player_id: string;
            /**
             * Position
             * @default
             */
            position: string;
            /**
             * Status
             * @description His injury status in the platform's words: 'O', 'Q'. Empty when fit.
             * @default
             */
            status: string;
            expected_return: components["schemas"]["ExpectedReturn"] | null;
        };
        /**
         * RosterPlan
         * @description Every move the manager has planned in one league, soonest first.
         */
        RosterPlan: {
            /** Moves */
            moves: components["schemas"]["PlannedMove"][];
            /**
             * Move
             * @description How the league brings a player in, which a planned add is: an add or claim, or a transfer.
             * @default waiver
             * @enum {string}
             */
            move: "waiver" | "transfer";
        };
        /**
         * ScheduleGrid
         * @description Every club's games over the league's lineup periods, and how hard each is.
         */
        ScheduleGrid: {
            /**
             * Period
             * @description What a column is, in the league's words: 'day', 'week', 'gameweek'.
             */
            period: string;
            /** Periods */
            periods: components["schemas"]["GridPeriod"][];
            /**
             * Rows
             * @description Alphabetical by club.
             */
            rows: components["schemas"]["GridRow"][];
            /**
             * Figures
             * @description The per-club figures every row carries.
             */
            figures: components["schemas"]["GridFigure"][];
            /**
             * Positions
             * @description The positions a game's strength is read against, in the order a filter offers them; empty where only every position at once is.
             */
            positions: string[];
            /**
             * Groups
             * @description The league's slots that take several of `positions` but not all: a filter by one means its own.
             */
            groups: components["schemas"]["PositionGroup"][];
            /**
             * Numbered
             * @description Whether a cell says its rank as a number, beside its tone and mark.
             * @default false
             */
            numbered: boolean;
            /**
             * Idle
             * @description What a club's period without a game is called: 'bye', 'blank'. Empty to say nothing.
             * @default
             */
            idle: string;
            /**
             * Note
             * @description Why the grid is not to be read as complete; empty for most.
             * @default
             */
            note: string;
        };
        /**
         * ScheduleRow
         * @description One week of your own season, played or still to come.
         */
        ScheduleRow: {
            /**
             * Label
             * @description What the league calls the week: 'Week 3', 'GW 12'.
             */
            label: string;
            /**
             * Week
             * @description Its number in the season, as a simulated season numbers it.
             * @default 0
             */
            week: number;
            /**
             * Date
             * @description When it is played, in the reader's words: 'Sep 14', 'Sat 13 Sep'.
             * @default
             */
            date: string;
            /**
             * Opponent
             * @description Who you play. Empty on a bye, which is not an opponent named 'bye'.
             * @default
             */
            opponent: string;
            /**
             * Detail
             * @description Their record, or however the league identifies them.
             * @default
             */
            detail: string;
            /**
             * Result
             * @description The score once it is played, the score so far while it is, and nothing before that.
             * @default
             */
            result: string;
            /**
             * Outcome
             * @description How it ended, once it has; None before, and while it is being played.
             */
            outcome: ("won" | "lost" | "drawn") | null;
            /**
             * Is Current
             * @default false
             */
            is_current: boolean;
            /**
             * Marks
             * @description What else falls in the week, in the league's words: 'Trade deadline'. Empty for most.
             */
            marks: string[];
            /**
             * Playoffs
             * @default false
             */
            playoffs: boolean;
            /**
             * Win
             * @description Your chance of winning it, for a week not yet decided in a simulated season: the week's own forecast for the week being played, the season's simulation for those after it. None otherwise.
             */
            win: number | null;
            /**
             * Categories
             * @description How each category ended for you, by the league's name, in its order, once a week won on categories is settled; empty before then, and in a points league.
             */
            categories: {
                [key: string]: "won" | "lost" | "drawn";
            };
        };
        /**
         * ScoreRange
         * @description One player's week as the simulation plays it: the 10th, 50th and 90th percentile of what he scores.
         */
        ScoreRange: {
            /**
             * Floor
             * @description Tenth percentile: nine weeks in ten he scores at least this.
             */
            floor: number;
            /** Median */
            median: number;
            /**
             * Ceiling
             * @description Ninetieth percentile: one week in ten he scores more.
             */
            ceiling: number;
            /**
             * Games
             * @description How many games the range sums: a week of three reads as three games' total, never a game's.
             * @default 1
             */
            games: number;
            /**
             * Unit
             * @description What it is counted in where that is not the league's points: 'value' for a category league's value (the scale of a game's Value), or the category a range of one category is in: '3PTM'.
             * @default
             */
            unit: string;
        };
        /**
         * ScoutReport
         * @description A scouting report for any competition: the model's judgement, with the week's own figures and items.
         *
         *     The first four fields are what the model wrote, as `ScoutAnswer` in
         *     `application/formats.py` describes them to it; the engine adds what it
         *     does not get to write, so nothing here asks it to leave a field alone.
         */
        ScoutReport: {
            /** Situation */
            situation: string;
            /** Focus */
            focus: string[];
            /** Moves */
            moves: components["schemas"]["Move"][];
            /** Strategy */
            strategy: string;
            /**
             * Tasks
             * @description The to-do items as computed, each carrying its verdict.
             */
            tasks: components["schemas"]["Action"][];
            /**
             * Headline
             * @description Figures read straight from the platform, never written by the model.
             */
            headline: components["schemas"]["Stat"][];
        };
        /**
         * SeasonLuck
         * @description Luck and lineup efficiency over the regular season played so far.
         */
        SeasonLuck: {
            /**
             * Weeks
             * @description How many weeks it counts.
             */
            weeks: number;
            /**
             * Through
             * @description The last week counted; None before any is settled.
             */
            through: number | null;
            /**
             * Fortune
             * @description What your luck adds up to; None where there is no head-to-head record to judge.
             */
            fortune: ("lucky" | "unlucky" | "even") | null;
            /**
             * Teams
             * @description Every team, luckiest first; yours is `mine`.
             */
            teams: components["schemas"]["TeamLuck"][];
            /** @description Your lineups against the best ones; None where they cannot be read. */
            lineup: components["schemas"]["LineupEfficiency"] | null;
            /**
             * Benched
             * @description What your lineups left on the bench, by week and player, the most first.
             */
            benched: components["schemas"]["BenchedStart"][];
            /**
             * Costs
             * @description The weeks the best lineups would have turned a category or the result.
             */
            costs: components["schemas"]["LineupCost"][];
            /** @description What players out hurt cost your weeks; None where who was out cannot be read. */
            injuries: components["schemas"]["InjuryCost"] | null;
        };
        /**
         * SessionStatus
         * @description How the server's last read of a platform with the person's session cookie went.
         */
        SessionStatus: {
            /** Fetched At */
            fetched_at: string | null;
            /**
             * Expired
             * @description Whether the platform refused the cookie now set.
             * @default false
             */
            expired: boolean;
        };
        /**
         * Setting
         * @description One configurable value, described without ever carrying a secret.
         */
        Setting: {
            /** Key */
            key: string;
            /** Field */
            field: string;
            /** Secret */
            secret: boolean;
            /** Present */
            present: boolean;
            /**
             * Kind
             * @enum {string}
             */
            kind: "text" | "boolean" | "integer" | "number" | "choice";
            /**
             * Choices
             * @default []
             */
            choices: string[];
            /**
             * Value
             * @default
             */
            value: string;
            /**
             * Shadowed
             * @default false
             */
            shadowed: boolean;
            /**
             * Effective
             * @default
             */
            effective: string;
            /**
             * Mode
             * @default
             */
            mode: string;
            /**
             * Hint
             * @default
             */
            hint: string;
            /**
             * Unlocks
             * @default
             */
            unlocks: string;
        };
        /**
         * SettingsGroup
         * @description The settings that unlock one thing, and what to know before setting them.
         */
        SettingsGroup: {
            /** Title */
            title: string;
            /** Note */
            note: string;
            /**
             * Section
             * @enum {string}
             */
            section: "platforms" | "ai" | "advanced";
            /**
             * Platform
             * @default
             */
            platform: string;
            /**
             * Syncs
             * @default false
             */
            syncs: boolean;
            /**
             * Switch
             * @default
             */
            switch: string;
            /**
             * Modes
             * @default {}
             */
            modes: {
                [key: string]: string;
            };
            /**
             * Writable
             * @default true
             */
            writable: boolean;
            /** Settings */
            settings: components["schemas"]["Setting"][];
        };
        /** SettingsUpdate */
        SettingsUpdate: {
            /** Values */
            values: {
                [key: string]: string;
            };
        };
        /**
         * ShopTarget
         * @description One trade giving the player shopped: who you would get, from whom, and the call on it as an offer.
         */
        ShopTarget: {
            /**
             * Call
             * @description The call this trade would get as an offer received: accept, close, decline.
             * @enum {string}
             */
            call: "accept" | "close" | "decline";
            idea: components["schemas"]["TradeIdea"];
            /**
             * Fit
             * @description Each category a week is won on, weakest first, as the trade moves your chance of taking it; empty in a points league.
             */
            fit: components["schemas"]["CategoryFit"][];
            /**
             * Pitch
             * @description What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.
             */
            pitch: string[];
        };
        /**
         * Shopping
         * @description Where one of your players could go: the trades giving him, accepts first, each priced as an offer is.
         */
        Shopping: {
            /** Player Id */
            player_id: string;
            /**
             * Player
             * @description His name, as the trades list him; empty where none was found.
             * @default
             */
            player: string;
            /** Targets */
            targets: components["schemas"]["ShopTarget"][];
            /**
             * Measure
             * @default points
             * @enum {string}
             */
            measure: "points" | "categories";
            /**
             * Ranked By
             * @default playoffs_change
             * @enum {string}
             */
            ranked_by: "playoffs_change" | "total";
            /**
             * Untouchable
             * @description Whether you marked him untouchable: never shopped.
             * @default false
             */
            untouchable: boolean;
            /**
             * Punted
             * @description The categories the league's build punts, which your side was measured without; none for no build.
             */
            punted: string[];
        };
        /**
         * Side
         * @description One team in a matchup — yours, or the one you are playing.
         */
        Side: {
            /** Name */
            name: string;
            /**
             * Record
             * @description Their season record now, in the league's own terms: '7-4', '6W 1D 4L'. Empty where the league keeps none — a classic FPL table — or would not say.
             * @default
             */
            record: string;
            /**
             * Detail
             * @description Anything else the league identifies a team by: 'GW12 picks'.
             * @default
             */
            detail: string;
            /**
             * Points
             * @description What they have scored, or are projected to.
             * @default
             */
            points: string;
            /** Lineup */
            lineup: components["schemas"]["Spot"][];
            /** Bench */
            bench: components["schemas"]["Spot"][];
            /**
             * Open Spots
             * @description Roster spots the team holds nobody in, outside its reserve: room to add a player without dropping one. 0 where the roster is full or the league does not say.
             * @default 0
             */
            open_spots: number;
            /**
             * Reserve
             * @description Players held in a slot that costs no roster spot and cannot start, such as injured reserve or taxi, in rows shaped like the bench's. Empty where the league has none.
             */
            reserve: components["schemas"]["Spot"][];
            /**
             * Starts Left
             * @description The games this side's lineups can still start this period, where a lineup is set day by day: each day, only as many of its players with a game as the league's slots can seat. None where the rows' `games_left` are the count.
             */
            starts_left: number | null;
        };
        /**
         * Slate
         * @description The real games one fantasy week is made of, and the clubs with none in it.
         */
        Slate: {
            /**
             * Games
             * @description In kickoff order.
             */
            games: components["schemas"]["Match"][];
            /**
             * Byes
             * @description Clubs with no game that week, alphabetical; empty where every club plays, or none has played yet.
             */
            byes: string[];
            /**
             * Note
             * @description One line on the slate as a whole, where it is not to be read as complete; empty for most.
             * @default
             */
            note: string;
            /**
             * Lineup
             * @description Your starters' matches that week, one week each, hardest first, where the competition rates its fixtures; empty elsewhere.
             */
            lineup: components["schemas"]["FixtureRun"][];
            /**
             * Days
             * @description Each day of the week with games, in order, and the games each side's lineup can start on it, where lineups are set a day at a time; empty elsewhere.
             */
            days: components["schemas"]["LineupDay"][];
        };
        /**
         * Spot
         * @description One place in a lineup, or one player on a bench.
         *
         *     Competition-neutral on purpose: a slot is "FLEX" in the NFL and "" in the
         *     Premier League, where a formation has positions but not named places, and
         *     both render the same.
         */
        Spot: {
            /**
             * Player Id
             * @description Identifier this competition uses, for opening the player.
             * @default
             */
            player_id: string;
            /**
             * Slot
             * @description Named place in the lineup, where the competition has them.
             * @default
             */
            slot: string;
            /** Player */
            player: string;
            /**
             * Mark
             * @description A role the row carries beyond its place, as the league abbreviates it — FPL's captain 'C' and vice-captain 'VC'. Shown as a chip beside the name; empty for most rows.
             * @default
             */
            mark: string;
            /**
             * Detail
             * @description Position, club and opponent, as that competition words it.
             */
            detail: string;
            /**
             * Value
             * @description The number the row turns on, with its unit: a projection, or once his game has kicked off, what he has scored.
             */
            value: string;
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
            /**
             * Today
             * @description Whether he plays in the scoring period under way, where a lineup is set day by day: 'vs TOR today', '@ BOS live', 'no game today'. Empty where the competition sets lineups by the week, or it is unknown.
             * @default
             */
            today: string;
            /**
             * Idle
             * @description He has no game today (`today`): a start there scores nothing until he is swapped out.
             * @default false
             */
            idle: boolean;
            /**
             * Kickoff
             * @description When his game starts, in UTC, while it has not: the page shows it in the viewer's own zone, as the hour beside `today` where a lineup is set by the day. None once it has kicked off, and where the time is unknown.
             */
            kickoff: string | null;
            /**
             * Scoring
             * @description Which kind of number `value` is: projected before his game, live while it is on, final after. None where the competition does not say.
             */
            scoring: ("projected" | "live" | "final") | null;
            /**
             * Scored
             * @description What he has scored, bare — empty until his game kicks off. Shown beside `projection`.
             * @default
             */
            scored: string;
            /**
             * Projection
             * @description What he is projected, shown beside what he has scored on every row that says how it scores — the guess beside the answer, and before kickoff the only number there is.
             * @default
             */
            projection: string;
            /**
             * Games Left
             * @description Games he has still to play this period: his club's left in a week played daily, one or none (a bye, a game under way) in a week played once, two in a double gameweek. None where unknown.
             */
            games_left: number | null;
            /**
             * Line
             * @description His figures in each category the league scores, in its order, where a row shows them as columns — a category week played, or his game today once it tips off. Labelled alike on every row of the side; empty for most.
             */
            line: components["schemas"]["Stat"][];
            /**
             * As Of
             * @description When the platform printed his figures on this row, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null for a row read fresh.
             */
            as_of: string | null;
            /** @description His week's floor, median and ceiling, as the week's simulation played it; None where unranged. */
            range: components["schemas"]["ScoreRange"] | null;
        };
        /**
         * StaleRead
         * @description One kind of read a league's pages stand on, held past the time it stays fresh.
         */
        StaleRead: {
            /**
             * What
             * @description What it is, in a word or two: rosters, scoreboard, players.
             */
            what: string;
            /**
             * Count
             * @description How many of the league's reads of this kind are stale.
             */
            count: number;
            /**
             * Since
             * Format: date-time
             * @description When the oldest of them was read, aware UTC.
             */
            since: string;
        };
        /**
         * StandingRow
         * @description One team in the league table.
         */
        StandingRow: {
            /** Rank */
            rank: number;
            /** Name */
            name: string;
            /**
             * Detail
             * @description Manager, or however the league identifies the entry.
             * @default
             */
            detail: string;
            /**
             * Record
             * @description In the league's own terms: '3-1', '2W 1D 1L'.
             * @default
             */
            record: string;
            /**
             * Points
             * @description What the table is actually sorted on.
             * @default
             */
            points: string;
            /**
             * Team Id
             * @description Addresses this team's roster. Empty where the platform cannot serve one.
             * @default
             */
            team_id: string;
            /**
             * Playoffs
             * @description Chance of a playoff place, formatted. Empty where the season is not simulated.
             * @default
             */
            playoffs: string;
            /**
             * Points Against
             * @description Points scored against, formatted; empty where none.
             * @default
             */
            points_against: string;
            /**
             * Waiver Budget
             * @description Waiver budget left, formatted: '$73'. Empty where none.
             * @default
             */
            waiver_budget: string;
            /**
             * Waiver Order
             * @description Place in the waiver order: '3'. Empty where none.
             * @default
             */
            waiver_order: string;
            /**
             * Is Mine
             * @default false
             */
            is_mine: boolean;
        };
        /**
         * Stat
         * @description One headline figure: where the team stands before any reading happens.
         *
         *     Computed by the provider from league state, never by the model — these are
         *     exact and a hallucinated rank or bank balance would be worse than none.
         */
        Stat: {
            /**
             * Label
             * @description Short name in the league's own vocabulary: 'Bank', 'Free transfers'.
             */
            label: string;
            /**
             * Value
             * @description Already formatted for display, with its unit: '£2.5m', '340,112', '0-0'.
             */
            value: string;
            /**
             * Tone
             * @description Whether this figure should pull the eye. 'warning' for something costing points now — points left on the bench, an expiring allowance — and 'good' for headroom worth spending.
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
            /**
             * Url
             * @description Where the figure comes from, to open: the article a headline is from. Empty for most.
             * @default
             */
            url: string;
            /**
             * Better
             * @description Which way this figure improves; null where it does not compare, like an opponent or a college.
             */
            better: ("higher" | "lower") | null;
            /**
             * Hint
             * @description What the label means, where it is the app's own measure rather than the league's: a tooltip.
             * @default
             */
            hint: string;
        };
        /**
         * StatGroup
         * @description A handful of related figures under a heading.
         *
         *     Twenty numbers in one list is a wall; the same twenty under "This week",
         *     "Season" and "Set pieces" can be read without looking for anything.
         */
        StatGroup: {
            /** Title */
            title: string;
            /** Stats */
            stats: components["schemas"]["Stat"][];
            /**
             * Note
             * @description What the heading says about the group as a whole: '2 available'.
             * @default
             */
            note: string;
            /**
             * Tab
             * @description Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.
             * @default
             */
            tab: string;
        };
        /**
         * StatRow
         * @description One line of a table across every column: a measure over the periods, or a game over the measures.
         */
        StatRow: {
            /** Label */
            label: string;
            /**
             * Values
             * @description One per column, in the same order. 'N/A' where that column has no answer — distinct from '0', which is an answer.
             */
            values: string[];
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "good" | "warning";
            /**
             * Better
             * @description Which way this measure improves; null where it does not.
             */
            better: ("higher" | "lower") | null;
            /**
             * Best
             * @description The cells holding the best figure, by index — set only on a comparison, and only where at least two figures compare and they differ.
             */
            best: number[];
        };
        /**
         * StatTable
         * @description Figures on a grid, so they can be read across as well as down.
         *
         *     A stack of per-season groups makes you hold last year's goals in your head
         *     while you scroll to this year's. A table puts them on one line, which is
         *     the whole reason anybody looks at more than one season — and a game log is
         *     the same grid turned the other way, a game to a row and a measure to a column.
         */
        StatTable: {
            /** Title */
            title: string;
            /**
             * Tab
             * @description Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.
             * @default
             */
            tab: string;
            /**
             * Columns
             * @description Column headings, the subject first: periods newest first, ['2026/27', '2025/26'], or measures, ['Pts', 'Snaps', 'Car'].
             */
            columns: string[];
            /** Rows */
            rows: components["schemas"]["StatRow"][];
            /**
             * Absent
             * @description What a cell reads where its column has no answer, so a client can tell it from a figure.
             * @default N/A
             */
            absent: string;
        };
        /**
         * Subject
         * @description Something on screen a question is asked with: one to-do item, by its key, one player, or one page.
         *
         *     Naming the thing is what lets the conversation be briefed on that thing
         *     and not the whole league.
         */
        Subject: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "task" | "player" | "page";
            /**
             * Key
             * @description The to-do item's key, the player's id, or one of ('today', 'roster', 'players', 'trades', 'standings', 'schedule', 'activity', 'fixtures', 'compare').
             */
            key: string;
        };
        /**
         * Summary
         * @description Where a team stands, with no analysis in it.
         *
         *     Everything here is read or computed from league state, so it is available
         *     the moment a page opens rather than after a model has answered.
         */
        Summary: {
            /** Headline */
            headline: components["schemas"]["Stat"][];
            mine: components["schemas"]["Side"] | null;
            opponent: components["schemas"]["Side"] | null;
            /** Actions */
            actions: components["schemas"]["Action"][] | null;
            /**
             * Budget
             * @description What the league rations the to-do list's adds and transfers by: empty where it rations none.
             */
            budget: components["schemas"]["MoveBudget"][];
            /** Fixtures */
            fixtures: components["schemas"]["Stat"][];
            /** @description One-time advantages the manager can spend, and what has become of each — carrying its own title, because the league names them: FPL calls them chips. None in a competition that has no such thing. */
            boosts: components["schemas"]["StatGroup"] | null;
            /**
             * Window
             * @description When this week actually is, already formatted — 'Week 1 · Sep 11-15', 'GW 2 · deadline Sat 22 Aug 10:30'. A week with no dates on it is a number.
             * @default
             */
            window: string;
            /**
             * Categories
             * @description A category league's head-to-head, one line per category, in the league's order. Empty in a points league, and in a week with no opponent.
             */
            categories: components["schemas"]["CategoryLine"][];
            /** @description The week as margins — one per category, or one of points — with the moves that turn them. None where the week is not forecast. */
            contest: components["schemas"]["Contest"] | null;
            /** @description Where this week sits in the season, for paging to another. None in a competition that shows only the week being played. */
            weeks: components["schemas"]["WeekRange"] | null;
            /** @description How the week ended for you, once it is settled; None before then, and in a week with no opponent. */
            result: components["schemas"]["WeekResult"] | null;
            /** @description Where you stand in the playoff bracket this week, where the league pairs its playoffs by one: None in the regular season, and in a competition that has no bracket. */
            bracket: components["schemas"]["BracketSpot"] | null;
            /** @description Which day of the week this shows, where it shows one day of a lineup set day by day: its rows are that day's slots and lines, and its categories that day's totals. None for a whole week. */
            days: components["schemas"]["DayRange"] | null;
        };
        /**
         * SyncMethod
         * @description One way the app can read a platform, and how to set it up, in the platform's own words.
         *
         *     Settings shows the one chosen, so a second platform read from the browser
         *     needs no page of its own: everything said about it comes from here.
         */
        SyncMethod: {
            /**
             * Mode
             * @description The value of its settings group's switch it is under: 'session'.
             */
            mode: string;
            /**
             * Title
             * @description What it is called: 'Session cookie'.
             */
            title: string;
            /**
             * Problem
             * @description What is wrong with it now, said first; empty while nothing is.
             * @default
             */
            problem: string;
            /**
             * Note
             * @description Said before its control and steps; empty where nothing is.
             * @default
             */
            note: string;
            /**
             * Renew
             * @description The label of a control taking a fresh session from the browser; empty where none can.
             * @default
             */
            renew: string;
            /**
             * Bookmark
             * @description The label of a bookmark to drag to the bookmarks bar; empty where it is none.
             * @default
             */
            bookmark: string;
            /**
             * Lead
             * @description Said just before `steps`: 'Or copy it by hand:'.
             * @default
             */
            lead: string;
            /**
             * Steps
             * @description How to set it up, in order; a `backticked` span is text to find or type.
             */
            steps: string[];
            /**
             * Unfinished
             * @description Whether it is the way in use and not yet working.
             * @default false
             */
            unfinished: boolean;
        };
        /**
         * SyncRun
         * @description A sync a person asked for: under way, finished, or failed. `idle` before the first.
         */
        SyncRun: {
            /**
             * Status
             * @enum {string}
             */
            status: "idle" | "running" | "done" | "failed";
            /**
             * League
             * @description The league it brings up to date; empty for every one.
             * @default
             */
            league: string;
            /**
             * Stored
             * @description How many reads it stored, once done.
             * @default 0
             */
            stored: number;
            /** Started At */
            started_at: string | null;
            /** Finished At */
            finished_at: string | null;
            /**
             * Detail
             * @description Why it failed, in words; empty otherwise.
             * @default
             */
            detail: string;
        };
        /**
         * TaskVerdict
         * @description The model's judgement on one computed to-do item.
         */
        TaskVerdict: {
            /** Task */
            task: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "AGREE" | "OVERRULE" | "WAIT";
            /** Reason */
            reason: string;
        };
        /**
         * TeamLuck
         * @description One team's season against its schedule and against everyone.
         */
        TeamLuck: {
            /** Team Id */
            team_id: string;
            /** Name */
            name: string;
            /**
             * Mine
             * @default false
             */
            mine: boolean;
            /** @description Its head-to-head record over the weeks counted; None where it plays no head-to-heads. */
            record: components["schemas"]["WinLoss"] | null;
            /** @description Its record had it played every other team every week counted. */
            all_play: components["schemas"]["WinLoss"];
            /**
             * Expected Wins
             * @description The wins its all-play rate earns over the weeks it played somebody, a tie half one.
             */
            expected_wins: number | null;
            /**
             * Luck
             * @description Wins over `expected_wins`, a tie half one: above nought the schedule helped.
             */
            luck: number | null;
        };
        /**
         * TeamNeeds
         * @description One team's needs, read against the rest of the league.
         *
         *     Keyed on the scoring format, never the sport: in a categories league the
         *     margins are categories; in a points league they are the lineup's positions.
         */
        TeamNeeds: {
            /** Team Id */
            team_id: string;
            /** Team */
            team: string;
            /**
             * Is Mine
             * @default false
             */
            is_mine: boolean;
            /**
             * Format
             * @enum {string}
             */
            format: "categories" | "points";
            /**
             * Weak
             * @description The categories, or positions, it sits furthest below the league in, weakest first.
             */
            weak: string[];
            /**
             * Spare
             * @description Those it sits furthest above the league in, strongest first: what it can give up.
             */
            spare: string[];
            /**
             * Fewer Wins
             * @description The categories the league awards to whoever has less of them — turnovers — so a player helps by putting up less. Empty in a points league.
             */
            fewer_wins: string[];
            /**
             * Crunch
             * @description Players due back soon from an injured slot with no open spot to return to; `detail` says when.
             */
            crunch: components["schemas"]["PlayerRef"][];
        };
        /**
         * TeamRef
         * @description One team in the league, addressable so its roster can be opened.
         */
        TeamRef: {
            /**
             * Team Id
             * @description Identifier this platform uses for a team, roster or entry.
             */
            team_id: string;
            /** Name */
            name: string;
            /**
             * Detail
             * @description Record, manager, or however the league identifies them.
             * @default
             */
            detail: string;
            /**
             * Url
             * @description This team on its own platform, where there is such a page.
             * @default
             */
            url: string;
            /**
             * Is Mine
             * @default false
             */
            is_mine: boolean;
        };
        /**
         * Thread
         * @description A conversation opened on the server; asked through its turns.
         */
        Thread: {
            /** Chat Id */
            chat_id: string;
        };
        /**
         * TradeIdea
         * @description A trade worth offering, priced in what it does to the playoff race and to the playoffs themselves.
         */
        TradeIdea: {
            /** Team Id */
            team_id: string;
            /**
             * Team
             * @description The manager to offer it to.
             */
            team: string;
            /** Giving */
            giving: string[];
            /** Receiving */
            receiving: string[];
            /**
             * Giving Ids
             * @description Who you give, by player id, in the order of `giving`: to open them.
             */
            giving_ids: string[];
            /**
             * Receiving Ids
             * @description Who you get, by player id, in the order of `receiving`.
             */
            receiving_ids: string[];
            /**
             * Playoffs
             * @description Your chance of a playoff place with the trade made.
             */
            playoffs: number;
            /**
             * Playoffs Change
             * @description That chance less your chance without it.
             */
            playoffs_change: number;
            /**
             * Their Playoffs Change
             * @description The same for the other side: what you would hand a rival.
             */
            their_playoffs_change: number;
            /**
             * Points
             * @description Your starters' projected points a week over the regular season left, with the trade less without it — or, where `Trades.measure` is categories, the categories you expect to win a week.
             */
            points: number;
            /**
             * Their Points
             * @description The same for theirs over every week left, which is the case for them saying yes.
             */
            their_points: number;
            /**
             * Playoff Points
             * @description Your starters' projected points a playoff week, with the trade less without it.
             */
            playoff_points: number | null;
            /**
             * Total
             * @description Your starters' expected points over the rest of the season, with the trade less without it: every regular-season week left, and each playoff week weighed by your chance of being in it.
             */
            total: number;
            /**
             * Their Playoffs
             * @description Their chance of a playoff place before the trade: out of it, they have only worth to weigh.
             * @default 0
             */
            their_playoffs: number;
            /**
             * Pickup
             * @description The free agent added to the roster spot a two-for-one frees, where not the list's shared one.
             * @default
             */
            pickup: string;
            /**
             * Form
             * @description The players in it whose own games move their price off their projection, and why, each said on the first trade he is in.
             */
            form: components["schemas"]["Stat"][];
            /** @description Whether the other side would take it: on the names each side gives, and on their weeks. */
            acceptance: components["schemas"]["Acceptance"] | null;
        };
        /**
         * TradeLog
         * @description Every trade you made this season, newest first.
         */
        TradeLog: {
            /** Trades */
            trades: components["schemas"]["LoggedTrade"][];
            /**
             * Measure
             * @default points
             * @enum {string}
             */
            measure: "points" | "value";
        };
        /**
         * TradePartner
         * @description A team a manager has traded with, and how often.
         */
        TradePartner: {
            /** Team */
            team: string;
            /** Trades */
            trades: number;
        };
        /**
         * TradeWindow
         * @description Whether a league takes trades now, why not where it does not, and its deadline where the league names one.
         */
        TradeWindow: {
            /** Open */
            open: boolean;
            /**
             * Closed Because
             * @description Why it is closed; null while it is open.
             */
            closed_because: ("deadline_passed" | "season_over" | "no_season") | null;
            /**
             * Deadline
             * @description The last day the league takes a trade, where its settings name one and it is known.
             */
            deadline: string | null;
        };
        /**
         * TradedSide
         * @description One side of a trade made, and what its players have scored since it went through.
         */
        TradedSide: {
            /** Players */
            players: string[];
            /** Player Ids */
            player_ids: string[];
            /**
             * Scored
             * @description What its players have scored since, in the log's measure; None until one of them has played.
             */
            scored: number | null;
            /**
             * Games
             * @description The games — or, where a week is one game, the weeks — that counts.
             */
            games: number;
        };
        /**
         * Trades
         * @description The trades worth offering, best first, with what most of them share said once rather than on each.
         */
        Trades: {
            /** Ideas */
            ideas: components["schemas"]["TradeIdea"][];
            /**
             * Measure
             * @description What each idea's figures for a lineup count: fantasy points, or expected categories won.
             * @default points
             * @enum {string}
             */
            measure: "points" | "categories";
            /** @description Whether the league takes trades now, and its deadline: none are listed while it is closed. */
            window: components["schemas"]["TradeWindow"];
            /**
             * Ranked By
             * @description The figure on each idea the list is ordered by: your playoff chance, or once that is safe, your starters' expected points over the rest of the season.
             * @default playoffs_change
             * @enum {string}
             */
            ranked_by: "playoffs_change" | "total";
            /**
             * Pickup
             * @description The free agent most of the two-for-ones would add to the spot they free; an idea names its own pickup only where it is someone else.
             * @default
             */
            pickup: string;
            /**
             * Punted
             * @description The categories the league's build punts, which your side was measured without; none for no build.
             */
            punted: string[];
        };
        /**
         * Turn
         * @description One thing said: by the person, or by the model.
         */
        Turn: {
            /**
             * Role
             * @enum {string}
             */
            role: "you" | "model";
            /** Text */
            text: string;
        };
        /**
         * UntouchableMark
         * @description Marking one player untouchable, or clearing the mark, as the page sends it.
         */
        UntouchableMark: {
            /** Player Id */
            player_id: string;
            /** Untouchable */
            untouchable: boolean;
        };
        /**
         * Untouchables
         * @description The players on your roster you will not let go, in one league, by id.
         *
         *     The manager's own judgement, which no figure here can overrule: none of
         *     them is ever named as a drop, given away in a trade idea, or sold.
         */
        Untouchables: {
            /** Player Ids */
            player_ids: string[];
        };
        /**
         * UsageTrend
         * @description One player's shares of the game, which way each moved, and why where it is known.
         */
        UsageTrend: {
            /**
             * Player Id
             * @description His id on the league's platform: what Add and Watch act on.
             */
            player_id: string;
            /** Name */
            name: string;
            /**
             * Position
             * @default
             */
            position: string;
            /**
             * Team
             * @default
             */
            team: string;
            /**
             * Status
             * @description His injury status in the platform's words; empty when fit.
             * @default
             */
            status: string;
            /**
             * Held
             * @enum {string}
             */
            held: "mine" | "rival" | "free";
            /**
             * Games
             * @description The recent games the figures rest on.
             */
            games: number;
            /**
             * Measures
             * @description His shares, the one that matters most first.
             */
            measures: components["schemas"]["Opportunity"][];
            /**
             * Rising
             * @description Whether his role is growing, if not yet breaking out (`rising`).
             */
            rising: boolean;
            /**
             * Breakout
             * @description Whether his role is breaking out (`breakout`).
             */
            breakout: boolean;
            /**
             * Lift
             * @description How far his shares moved together (`lift`): the board's order.
             */
            lift: number;
            /** @description The teammate whose absence his role grew in, where one is out; null otherwise. */
            reason: components["schemas"]["RoleDependence"] | null;
            /**
             * New Starter
             * @description Whether he started each of his recent games after coming off the bench before.
             * @default false
             */
            new_starter: boolean;
            /**
             * Start Source
             * @description Where his starts were read from (`new_starter`): reported by a box score or the game, or inferred from his playing time where none named its starters; null where no starts were read.
             */
            start_source: ("reported" | "inferred") | null;
        };
        /**
         * UsageTrends
         * @description A league's board of usage trends: yours, the rising roles on the wire, and the league's.
         */
        UsageTrends: {
            /**
             * Recent
             * @description What the recent figures cover: 'last 5 games', 'last 3 weeks'.
             */
            recent: string;
            /**
             * Season
             * @description What they are set beside: 'season', 'last 6 wks'.
             */
            season: string;
            /**
             * Trends
             * @description Biggest lift first.
             */
            trends: components["schemas"]["UsageTrend"][];
            /**
             * Wire Rising
             * @description Every rising role nobody holds, the board's cap aside: what the page opens on.
             * @default 0
             */
            wire_rising: number;
            /**
             * Wire Breakouts
             * @description How many of `wire_rising` are breaking out.
             * @default 0
             */
            wire_breakouts: number;
            /**
             * Watchable
             * @description Whether a free agent can be starred, so the to-do list names an add once his role opens.
             * @default false
             */
            watchable: boolean;
        };
        /**
         * WatchMark
         * @description Starring one player, or clearing his star, as the page sends it.
         */
        WatchMark: {
            /** Player Id */
            player_id: string;
            /** Watched */
            watched: boolean;
        };
        /**
         * Watchlist
         * @description The players the manager starred on the wire, by id, in the order starred.
         */
        Watchlist: {
            /** Player Ids */
            player_ids: string[];
        };
        /**
         * WeekAhead
         * @description One coming week for your roster: what its best lineup projects, and what to do if that is short.
         *
         *     Byes and injuries are known weeks out, and a week where several land at
         *     once is a loss that can be seen coming: this is where it is seen, while
         *     there is a waiver run or two to fix it.
         */
        WeekAhead: {
            /** Week */
            week: number;
            /**
             * Points
             * @description Your best legal lineup's projection that week.
             */
            points: number;
            /**
             * Missing
             * @description Regular starters who will not play that week, and why: 'Josh Allen (bye)'.
             */
            missing: string[];
            /**
             * Short By
             * @description How far the week falls below the usual one; negative where it is above.
             */
            short_by: number;
            /**
             * Short
             * @description Whether the week falls far enough below the usual to act on.
             */
            short: boolean;
            /**
             * Light
             * @description Regulars with few games that week, where a week counts games: 'Jalen Brunson (2 games)'.
             */
            light: string[];
            /**
             * Heavy
             * @description Whether most clubs play four or more games that week: a stream brings more of them.
             * @default false
             */
            heavy: boolean;
            /**
             * Provisional
             * @description Whether the league has days of that week still to schedule, so its games are a floor.
             * @default false
             */
            provisional: boolean;
            /**
             * Fix
             * @description The pickup that closes most of the gap, and who to drop for him.
             * @default
             */
            fix: string;
            /**
             * Gain
             * @description What that pickup adds to the week, in its competition's measure.
             * @default 0
             */
            gain: number;
        };
        /**
         * WeekRange
         * @description Which week a page shows, the week being played, and how far either way the season can be browsed.
         */
        WeekRange: {
            /** Week */
            week: number;
            /** Current */
            current: number;
            /** First */
            first: number;
            /** Last */
            last: number;
        };
        /**
         * WeekResult
         * @description How a settled week ended for you, as figures rather than a headline's words: who won, and by what.
         *
         *     A points week carries its `margin`; a categories week its tally of categories. A page words it ("W by 12",
         *     "L 3-6"), so no figure is read back out of a sentence.
         */
        WeekResult: {
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "won" | "lost" | "drawn";
            /**
             * Margin
             * @description Points for less points against, in a week won on points; None in a categories one.
             */
            margin: number | null;
            /**
             * Won
             * @description Categories won, in a week won on categories; None otherwise.
             */
            won: number | null;
            /**
             * Lost
             * @description Categories lost, the same way.
             */
            lost: number | null;
            /**
             * Tied
             * @description Categories level, the same way.
             */
            tied: number | null;
        };
        /**
         * WinLoss
         * @description Wins, losses and ties.
         */
        WinLoss: {
            /**
             * Wins
             * @default 0
             */
            wins: number;
            /**
             * Losses
             * @default 0
             */
            losses: number;
            /**
             * Ties
             * @default 0
             */
            ties: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    list_sports: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Competition"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    capabilities: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Capabilities"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_leagues: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LeagueRef"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    refresh: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Refreshed"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    freshness: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Freshness"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    inbox: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Inbox"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pins: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PinnedLeagues"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pin: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LeaguePin"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PinnedLeagues"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    read_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettingsGroup"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    save_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SettingsUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettingsGroup"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    login_state: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginState"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_login: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginState"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    capture_status: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaptureStatus"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    ingest_capture: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Capture"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaptureReceipt"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    renew_session: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RenewedSession"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    sync_run: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SyncRun"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_sync: {
        parameters: {
            query?: {
                league?: string;
            };
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SyncRun"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    capture_plan: {
        parameters: {
            query?: {
                leagues?: string;
            };
            header?: never;
            path: {
                platform: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CapturePlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    roster: {
        parameters: {
            query?: {
                /** @description Column to order by. Empty means the competition's own ranking; 'needs', by your needs. */
                sort?: string;
                descending?: boolean;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerCard"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    usage_trends: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UsageTrends"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    player: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                player_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerDetail"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    player_tab: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                player_id: string;
                tab: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerDetail"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    compare: {
        parameters: {
            query: {
                ids: string[];
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerComparison"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    search_players: {
        parameters: {
            query?: {
                search?: string;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerRef"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    untouchables: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Untouchables"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    mark_untouchable: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UntouchableMark"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Untouchables"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    plans: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    plan_move: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlannedMoveDraft"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    replan_move: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                move_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlannedMoveDraft"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    unplan_move: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                move_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    watchlist: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Watchlist"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    mark_watched: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WatchMark"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Watchlist"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    week: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Summary"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    week_of: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                week: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Summary"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    games_of: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                week: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Slate"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    schedule_grid: {
        parameters: {
            query?: {
                week?: number | null;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleGrid"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    day_of: {
        parameters: {
            query?: {
                day?: string | null;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
                week: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Summary"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    decide: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ItemDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ItemMark"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    free_agents: {
        parameters: {
            query?: {
                /** @description Column to order by. Empty means the competition's own ranking; 'needs', by your needs. */
                sort?: string;
                descending?: boolean;
                offset?: number;
                limit?: number;
                /** @description Keep only this position. Empty keeps all. */
                position?: string;
                /** @description Keep only this club's players (`PlayerCard.club`). Empty keeps all. */
                club?: string;
                /** @description Substring match across a row's own values. */
                search?: string;
                /** @description One of the page's `views` to list instead of the whole pool. Empty is the pool. */
                view?: string;
                /** @description Keep only streamers, or only keepers. Null keeps all. */
                pickup?: ("streamer" | "keeper") | null;
                /** @description Keep only these players, by id. Empty keeps all. */
                ids?: string[];
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerPage"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    kept_calls: {
        parameters: {
            query: {
                ids: string[];
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerCall"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    judge_free_agents: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JudgeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerCall"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    teams: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeamRef"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    team_needs: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeamNeeds"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    team_managers: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ManagerProfiles"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    team_roster: {
        parameters: {
            query?: {
                /** @description Column to order by. Empty means the competition's own ranking; 'needs', by your needs. */
                sort?: string;
                descending?: boolean;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
                team_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayerCard"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    team_outlook: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
                team_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Outlook"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    season: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LeagueSchedule"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    race: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlayoffRace"] | null;
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    outlook: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Outlook"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    planner: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MovePlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    moves: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoggedMove"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    category_profile: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryProfile"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    build: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BuildPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    choose_build: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Build"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BuildPlan"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    build_buy: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BuildBuys"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    accuracy: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Accuracy"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    luck: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SeasonLuck"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    trades: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Trades"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    trade_window: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TradeWindow"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    offer: {
        parameters: {
            query: {
                /** @description The team offering it. */
                team_id: string;
                /** @description Your players it asks for. */
                giving_ids: string[];
                /** @description Their players it gives you. */
                receiving_ids: string[];
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OfferVerdict"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    record_offer: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Offer"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OfferVerdict"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    counters: {
        parameters: {
            query: {
                /** @description The team offering it. */
                team_id: string;
                /** @description Your players it asks for. */
                giving_ids: string[];
                /** @description Their players it gives you. */
                receiving_ids: string[];
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Counters"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    shop: {
        parameters: {
            query: {
                player_id: string;
                team_id?: string | null;
            };
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Shopping"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    trade_log: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TradeLog"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    judgment: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Judgment"] | null;
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    judge: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScoutReport"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    open_chat: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: string;
                league_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Thread"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    turns: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chat_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Turn"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    ask: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chat_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Turn"][];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
}
