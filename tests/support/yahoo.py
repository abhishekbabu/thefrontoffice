"""Yahoo's transport, standing in: the SDK context both the login and the league reader ask through, the
frontend host the session reader fetches from, and the XML they answer in."""

import threading
from collections.abc import Mapping
from dataclasses import dataclass, field

from support.http import http_error


class FakeContext:
    """Stands in for yahoofantasy's Context, answering in Yahoo's own XML, which the real parser reads.

    `answers` maps the start of a query to its response; any other query gets
    `response`.
    """

    def __init__(
        self,
        response: str = "<fantasy_content/>",
        error: Exception | None = None,
        answers: dict[str, str] | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.answers = answers or {}
        self.fail_first: list[Exception] = []
        """Raised one per request, before any answer."""
        self.requests: list[tuple[str, str | bool]] = []
        self.barrier: threading.Barrier | None = None
        """Held by each request until all its parties arrive, so serial requests never finish."""

    def make_request(self, url: str, league: str | bool = False) -> str:
        self.requests.append((url, league))
        self._fail()
        if self.barrier:
            self.barrier.wait()
        return self._answer(url)

    def _fail(self) -> None:
        if self.fail_first:
            raise self.fail_first.pop(0)
        if self.error:
            raise self.error

    def _answer(self, query: str) -> str:
        return next((xml for prefix, xml in self.answers.items() if query.startswith(prefix)), self.response)

    @property
    def queries(self) -> list[str]:
        return [query for query, _ in self.requests]


@dataclass
class FrontendResponse:
    """What Yahoo's frontend host answers one request with."""

    status_code: int = 200
    text: str = "<fantasy_content/>"
    headers: dict[str, str] = field(default_factory=dict)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise http_error(self.status_code)


@dataclass
class FakeFrontend:
    """Stands in for the `requests` session the session reader fetches Yahoo's frontend host through.

    `answers` maps the end of a URL to its body; any other URL is a 404. Each
    of `statuses`, by the same fragment, answers that status instead. Every
    request is kept, headers and all.
    """

    answers: dict[str, str] = field(default_factory=dict)
    statuses: dict[str, int] = field(default_factory=dict)
    requests: list[tuple[str, dict[str, str], bool]] = field(default_factory=list)

    def get(self, url: str, *, headers: Mapping[str, str], timeout: int, allow_redirects: bool) -> FrontendResponse:
        self.requests.append((url, dict(headers), allow_redirects))
        status = next((code for fragment, code in self.statuses.items() if url.endswith(fragment)), None)
        if status is not None:
            return FrontendResponse(status, "")
        body = next((xml for fragment, xml in self.answers.items() if url.endswith(fragment)), None)
        return FrontendResponse(200, body) if body is not None else FrontendResponse(404, "")

    @property
    def urls(self) -> list[str]:
        return [url for url, _, _ in self.requests]


# ── Yahoo's XML ─────────────────────────────────────────────────────────


def players_xml(*names: str, first: int = 0, waivers: Mapping[str, str] | None = None) -> str:
    """A league's players response, as Yahoo serves it; keys count up from `first`.

    `waivers` names who sits on them, and the ISO day each clears them, as a page asked with `out=ownership` says.
    """
    clearing = waivers or {}
    rows = "".join(
        f"<player><player_key>466.p.{i}</player_key><name><full>{name}</full></name><display_position>PF</display_position>"
        f"<editorial_team_abbr>LAL</editorial_team_abbr>"
        + (
            f"<ownership><waiver_date>{clearing[name]}</waiver_date><ownership_type>waivers</ownership_type></ownership>"
            if name in clearing
            else ""
        )
        + "</player>"
        for i, name in enumerate(names, start=first)
    )
    return (
        '<fantasy_content xmlns="http://fantasysports.yahooapis.com/fantasy/v2/base.rng">'
        f'<league><players count="{len(names)}">{rows}</players></league></fantasy_content>'
    )


def averaged_xml(key: str, coverage: str, stats: dict[str, str], points: str = "") -> str:
    """A player carrying his line over `coverage`, as a response asked for with `/stats;type=` lists him."""
    line = "".join(f"<stat><stat_id>{k}</stat_id><value>{v}</value></stat>" for k, v in stats.items())
    scored = f"<player_points><coverage_type>{coverage}</coverage_type><total>{points}</total></player_points>"
    return (
        f"<player><player_key>{key}</player_key><name><full>Player {key}</full></name>"
        f"<player_stats><coverage_type>{coverage}</coverage_type><stats>{line}</stats></player_stats>"
        + (scored if points else "")
        + "</player>"
    )


def signalled_xml(key: str, *, original: int = 0, seasons: dict[int, int] | None = None, pick: str = "") -> str:
    """A player carrying his ranks and draft figures, as a response asked for with `out=ranks,draft_analysis`
    lists him: Yahoo's rank, each season's, and his average pick, each left out where not given."""
    ranks = (
        f"<player_rank><rank_type>OR</rank_type><rank_value>{original}</rank_value></player_rank>" if original else ""
    ) + "".join(
        f"<player_rank><rank_type>S</rank_type><rank_value>{rank}</rank_value><rank_season>{season}</rank_season>"
        "</player_rank>"
        for season, rank in (seasons or {}).items()
    )
    drafted = f"<draft_analysis><average_pick>{pick}</average_pick></draft_analysis>" if pick else ""
    return (
        f"<player><player_key>{key}</player_key><name><full>Player {key}</full></name>"
        f"<player_ranks>{ranks}</player_ranks>{drafted}</player>"
    )


def league_players_xml(*players: str) -> str:
    """A league's players response listing these player elements."""
    return f"<fantasy_content><league><players>{''.join(players)}</players></league></fantasy_content>"


def teams_xml(*teams: str) -> str:
    return f"<fantasy_content><league><teams>{''.join(teams)}</teams></league></fantasy_content>"


def league_standings_xml(*teams: str) -> str:
    """A league's standings response: its teams under `standings`, each carrying `team_standings`."""
    return f"<fantasy_content><league><standings><teams>{''.join(teams)}</teams></standings></league></fantasy_content>"


def team_xml(key: str, name: str, *, mine: bool = False, adds: int = 0, standings: str = "", extra: str = "") -> str:
    owned = "<is_owned_by_current_login>1</is_owned_by_current_login>" if mine else ""
    return (
        f"<team><team_key>{key}</team_key><name>{name}</name>{owned}"
        f"<roster_adds><value>{adds}</value></roster_adds>{extra}{standings}</team>"
    )


def standings_xml(rank: int, wins: int, losses: int, ties: int, points: str, extra: str = "") -> str:
    return (
        f"<team_standings><rank>{rank}</rank><points_for>{points}</points_for>{extra}<outcome_totals>"
        f"<wins>{wins}</wins><losses>{losses}</losses><ties>{ties}</ties></outcome_totals></team_standings>"
    )


def roster_xml(*players: str) -> str:
    return f"<fantasy_content><team><roster><players>{''.join(players)}</players></roster></team></fantasy_content>"


def rostered_xml(
    name: str, slot: str, status: str = "", note: str = "", stats: dict[str, str] | None = None, points: str = ""
) -> str:
    """A player on a roster; `stats` and `points` are his line over a week played, as a week's roster carries them."""
    line = "".join(f"<stat><stat_id>{k}</stat_id><value>{v}</value></stat>" for k, v in (stats or {}).items())
    return (
        f"<player><player_key>466.p.{len(name)}</player_key><name><full>{name}</full></name>"
        f"<display_position>PG,SG</display_position><editorial_team_abbr>BOS</editorial_team_abbr>"
        f"<status>{status}</status><injury_note>{note}</injury_note>"
        f"<selected_position><position>{slot}</position></selected_position>"
        + (f"<player_stats><stats>{line}</stats></player_stats>" if stats else "")
        + (f"<player_points><total>{points}</total></player_points>" if points else "")
        + "</player>"
    )


def _side_xml(key: str, name: str, points: str, blocks: str, projected: str = "", games: int | None = None) -> str:
    forecast = f"<team_projected_points><total>{projected}</total></team_projected_points>" if projected else ""
    played = (
        f"<team_remaining_games><total><completed_games>{games}</completed_games></total></team_remaining_games>"
        if games is not None
        else ""
    )
    return (
        f"<team><team_key>{key}</team_key><name>{name}</name><team_points><total>{points}</total></team_points>"
        f"{forecast}<team_stats><stats><stat><stat_id>18</stat_id><value>{blocks}</value></stat></stats></team_stats>"
        f"{played}</team>"
    )


def scoreboard_xml(
    start: str = "2026-02-09",
    end: str = "2026-02-15",
    projected: tuple[str, str] = ("", ""),
    games: tuple[int, int] | None = None,
) -> str:
    mine, theirs = (
        _side_xml("t1", "Mine", "50", "12", projected[0], games[0] if games else None),
        _side_xml("t2", "Theirs", "60", "17", projected[1], games[1] if games else None),
    )
    matchup = (
        f"<matchup><week_start>{start}</week_start><week_end>{end}</week_end><teams>{mine}{theirs}</teams></matchup>"
    )
    return (
        f"<fantasy_content><league><scoreboard><matchups>{matchup}</matchups></scoreboard></league></fantasy_content>"
    )


def leagues_xml(*leagues: str) -> str:
    """A login's league list for one game, as Yahoo serves it."""
    return f"<fantasy_content><users><user><games><game><leagues>{''.join(leagues)}</leagues></game></games></user></users></fantasy_content>"


def league_xml(
    key: str,
    name: str,
    *,
    current: int | None = None,
    start: int = 1,
    end: int = 20,
    renew: str = "",
    scoring: str = "",
) -> str:
    weeks = f"<current_week>{current}</current_week><start_week>{start}</start_week><end_week>{end}</end_week>"
    renewed = f"<renew>{renew}</renew>" if renew else ""
    renewed += f"<scoring_type>{scoring}</scoring_type>" if scoring else ""
    return f"<league><league_key>{key}</league_key><name>{name}</name>{weeks if current else ''}{renewed}</league>"
