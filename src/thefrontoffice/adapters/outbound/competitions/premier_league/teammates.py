"""Whose absence an FPL player's points hang on, and what he has scored without them.

FPL publishes each player's match-by-match minutes only on his own page
(`element-summary`), a request apiece, so a split is read only where a page
needs it: the players it shows, and the regulars at their clubs in their
position. Those pages are read for finished gameweeks alone and kept under the
last of them, so a squad costs its requests once a gameweek.

Whose absence counts, in football:

- a **regular**: he has started `REGULAR` of his club's finished matches
  (FPL's own `starts` against the club's results), so his place is one;
- at the player's own position, as FPL lists it;
- and out or in doubt now (`rules.likely`), or having sat out one of the
  club's last `ROLE_GAMES` matches.

A teammate's match counts as one he missed where he did not take the field,
or was on for under `LEFT_EARLY` minutes; how the matches part, and how a
split reads, is shared with the other competitions (`competitions/teammates.py`).
"""

import logging
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions import teammates
from thefrontoffice.adapters.outbound.competitions.premier_league import news
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import likely, plays
from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLSource
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import Fixture, Player, PlayerGame
from thefrontoffice.domain.models import RoleDependence, RoleTeammate

logger = logging.getLogger(__name__)

REGULAR = 0.6
"""The share of his club's finished matches a player has to have started for his absence to be weighed."""

ROLE_GAMES = 3
"""How many of the club's latest matches an absence is looked for in: about a month of football."""

LEFT_EARLY = 30
"""Minutes under which a teammate's match reads as one he missed: subbed on late, or off hurt early."""


@dataclass(frozen=True)
class Outing:
    """One match a player took the field in, as a split reads it (`teammates.Outing`)."""

    game: int
    """The match's place in the season's finished matches, oldest first: a double gameweek is two."""

    team: str
    partial: bool
    points: int


@dataclass(frozen=True)
class Matches:
    """The season's finished matches: which one a player's log row was, and for which club, and how many each club has
    played."""

    by_row: Mapping[tuple[int, str, bool], tuple[int, str]]
    """(gameweek, opponent, at home) to (the match's place, his club)."""

    played: Mapping[str, int]


def matches(fixtures: Iterable[Fixture]) -> Matches:
    """The finished matches among `fixtures`, each placed in the order they were played."""
    done = sorted(
        (f for f in fixtures if f.finished and f.event is not None),
        key=lambda f: (f.event or 0, f.kickoff.timestamp() if f.kickoff else 0.0),
    )
    by_row: dict[tuple[int, str, bool], tuple[int, str]] = {}
    played: Counter[str] = Counter()
    for place, fixture in enumerate(done):
        event = fixture.event or 0
        by_row[(event, fixture.away, True)] = (place, fixture.home)
        by_row[(event, fixture.home, False)] = (place, fixture.away)
        played.update((fixture.home, fixture.away))
    return Matches(by_row=by_row, played=played)


def outings(games: Iterable[PlayerGame], found: Matches) -> list[Outing]:
    """The finished matches he played, oldest first; a row for a match not yet over is left out."""
    played = []
    for game in games:
        where = found.by_row.get((game.event, game.opponent, game.home))
        if where is None or not game.played:
            continue
        place, team = where
        played.append(Outing(game=place, team=team, partial=game.minutes < LEFT_EARLY, points=game.points))
    return sorted(played, key=lambda outing: outing.game)


def regular(player: Player, found: Matches) -> bool:
    """Whether he has started `REGULAR` of his club's finished matches."""
    club = found.played.get(player.team, 0)
    return club > 0 and player.starts >= REGULAR * club


def short_status(player: Player) -> str:
    """'O' ruled out, 'S' suspended, '75%' in doubt; empty where he is fit."""
    if not plays(player):
        return "S" if player.status == "s" else "O"
    if player.chance_of_playing is not None and player.chance_of_playing < 100:
        return f"{player.chance_of_playing}%"
    return ""


@dataclass(frozen=True)
class Split:
    """His points a match without a teammate, and with him."""

    teammate: Player
    without: float
    games: int
    alongside: float | None
    alongside_games: int

    @property
    def back(self) -> bool:
        """Whether the teammate is due to play — not ruled out — so the figure with him is the one that counts."""
        return plays(self.teammate)

    def dependence(self) -> RoleDependence:
        """The split as the API carries it (`RoleDependence`), the teammate's return as FPL's news has it."""
        mate = self.teammate
        status = short_status(mate)
        alongside = f"{self.alongside:.1f}" if self.alongside is not None else None
        return teammates.dependence(
            [
                RoleTeammate(
                    name=mate.full_name or mate.name,
                    player_id=str(mate.id),
                    position=mate.position,
                    status=status,
                    expected_return=news.expected_return(mate),
                )
            ],
            back=self.back,
            label=teammates.heading(self.back, mate.full_name or mate.name, f"{mate.position}, {status or 'back'}"),
            figures=teammates.figures(self.back, f"{self.without:.1f}", self.games, alongside, self.alongside_games),
            measure="pts",
            without=self.without,
            games=self.games,
            alongside=self.alongside,
            alongside_games=self.alongside_games,
            gain=self.without - self.alongside if self.alongside is not None else None,
            tone=teammates.tone(self.back, self.without, self.alongside),
        )


class Roles:
    """The splits for a page of players, read from their logs and their clubs' regulars'."""

    def __init__(
        self,
        catalog: Mapping[int, Player],
        found: Matches | None = None,
        appearances: Mapping[int, list[Outing]] | None = None,
    ):
        self.catalog = catalog
        self.found = found or Matches(by_row={}, played={})
        self.appearances = appearances or {}
        self._absent = teammates.recently_absent(
            {str(pid): games for pid, games in self.appearances.items()}, ROLE_GAMES
        )

    def weighed(self, player: Player) -> list[Player]:
        """His club's regulars at his position whose absence is worth weighing: out or in doubt now, or lately."""
        return [
            mate
            for mate in regulars(self.catalog.values(), self.found, player)
            if not likely(mate) or str(mate.id) in self._absent
        ]

    def splits(self, player: Player) -> list[Split]:
        """His points a match without each of them and with, the teammate out now first, then the widest gap."""
        found = [s for mate in self.weighed(player) if (s := self._split(player, mate)) is not None]
        return sorted(found, key=lambda s: (s.back, -abs(s.without - (s.alongside or s.without))))

    def dependences(self, player: Player) -> list[RoleDependence]:
        return [split.dependence() for split in self.splits(player)]

    def dependence(self, player: Player) -> RoleDependence | None:
        """The one that matters most, for his row; the rest are in his drawer."""
        return next((split.dependence() for split in self.splits(player)), None)

    def _split(self, player: Player, mate: Player) -> Split | None:
        parted = teammates.parted(self.appearances.get(player.id, []), self.appearances.get(mate.id, []), player.team)
        if not parted.without:
            return None
        return Split(
            teammate=mate,
            without=teammates.mean([game.points for game in parted.without]),
            games=len(parted.without),
            alongside=teammates.mean([game.points for game in parted.alongside]) if parted.alongside else None,
            alongside_games=len(parted.alongside),
        )


def regulars(catalog: Iterable[Player], found: Matches, player: Player) -> list[Player]:
    """The regulars at his club in his position, himself left out."""
    return [
        mate
        for mate in catalog
        if mate.team == player.team and mate.position == player.position and mate.id != player.id
        if regular(mate, found)
    ]


def read(client: FPLSource, players: Sequence[Player]) -> Roles:
    """The splits for `players`: their logs and their clubs' regulars' in their positions, one parallel batch.

    Enrichment: a log that will not load leaves its player without splits, and a
    season that will not load leaves every one without, never the page.
    """
    catalog = client.get_players()
    try:
        found = matches(client.get_season_fixtures())
        over = [week.id for week in client.get_gameweeks() if week.finished]
    except FPLAPIError as e:
        logger.warning(f"Reading no teammate splits, the season will not load: {e}")
        return Roles(catalog=catalog)
    if not over or not players:
        return Roles(catalog=catalog)
    wanted: dict[int, None] = {}
    for player in players:
        wanted[player.id] = None
        wanted.update(dict.fromkeys(mate.id for mate in regulars(catalog.values(), found, player)))
    logs = client.get_player_summaries(list(wanted), through=max(over))
    return Roles(catalog, found, {pid: outings(log.games, found) for pid, log in logs.values.items()})
