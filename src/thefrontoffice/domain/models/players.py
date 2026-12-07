"""Players as the app lists and details them: pages of cards, stat tables, comparisons."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

from thefrontoffice.domain.models.activity import ActivityRow
from thefrontoffice.domain.models.claims import ClaimWindow
from thefrontoffice.domain.models.ranges import ScoreRange
from thefrontoffice.domain.models.roles import ExpectedReturn, RoleDependence
from thefrontoffice.domain.models.season import PlayoffRun
from thefrontoffice.domain.models.trade_value import MarketRead
from thefrontoffice.domain.models.values import Better, Stat, Tone

PAGE_SIZE = 50
"""Rows a page of a player list holds unless the caller asks for another number."""

MAX_PAGE = 200
"""The most rows one page may hold: as many as a screen could ever show at once."""

NEEDS_SORT = "needs"
"""The order a wire is asked for by your needs (`PlayerQuery.sort`): the to-do list's adds first, then the rest by how
much they give of what your team is short of. Lower case, so no column heading is ever taken for it."""

Pickup = Literal["streamer", "keeper"]
"""What an add is for: a streamer plays this week's games and goes again; a keeper is worth his spot for the
rest of the season."""


class PlayerOrder(BaseModel):
    """Which column a player list is ordered by, and which way.

    One rule for every list, whether a page of the wire or a whole roster:
    the number behind a formatted column where the card has one — "£15.5m"
    sorted as text sits below "£9.0m" — and rows with nothing in the column
    kept last in both directions.
    """

    sort: str = Field(
        default="",
        description=f"Column to order by. Empty means the competition's own ranking; {NEEDS_SORT!r}, by your needs.",
    )
    descending: bool = True

    def ordered(self, cards: list[PlayerCard]) -> list[PlayerCard]:
        """`cards` in this order, or as they came where no column is named.

        Blanks stay last either way, which a sort key cannot express on its
        own: fold "is it missing" into the key and reversing the sort brings
        them to the top, where they push every real answer off the first page.
        """
        column = self.sort
        if not column:
            return cards
        numeric = any(column in card.values for card in cards)

        def has_value(card: PlayerCard) -> bool:
            return column in card.values if numeric else bool(card.columns.get(column))

        def key(card: PlayerCard) -> float | str:
            return card.values[column] if numeric else card.columns.get(column, "").casefold()

        present = [card for card in cards if has_value(card)]
        missing = [card for card in cards if not has_value(card)]
        return sorted(present, key=key, reverse=self.descending) + missing


class PlayerQuery(PlayerOrder):
    """How much of a player list to return, in what order, and which of it.

    A football league's free-agent pool is four thousand players, so the list
    is a window onto a ranking rather than the ranking itself — which means
    the sort has to happen where the whole list is, not in the browser holding
    one page of it.
    """

    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=PAGE_SIZE, ge=1, le=MAX_PAGE)
    position: str = Field(default="", description="Keep only this position. Empty keeps all.")
    club: str = Field(default="", description="Keep only this club's players (`PlayerCard.club`). Empty keeps all.")
    search: str = Field(default="", description="Substring match across a row's own values.")
    view: str = Field(
        default="", description="One of the page's `views` to list instead of the whole pool. Empty is the pool."
    )
    pickup: Pickup | None = Field(default=None, description="Keep only streamers, or only keepers. Null keeps all.")
    ids: list[str] = Field(default_factory=list, description="Keep only these players, by id. Empty keeps all.")


Lineup = Literal["starter", "bench", "reserve"]
"""Where a rostered player sits: in the lineup, on the bench, or in a reserve slot that costs no roster spot."""

PLAYER_COLUMN = "Player"
"""The column holding a player's name, in every competition's table."""

POSITION_COLUMN = "Pos"
"""The column holding a player's position, in every competition's table: what one position filter reads."""

CLUB_COLUMN = "Team"
"""The column holding a player's club, abbreviated, where a table heads it so."""

STATUS_COLUMN = "Status"
"""The column holding a player's availability, in the platform's own words."""

SLOT_COLUMN = "Slot"
"""The column holding where a rostered player sits in the lineup."""

OPPONENT_COLUMN = "Opponent"
"""Who a player faces this week, in words; where it has a number behind it, how soft that matchup is."""

MARKET_COLUMN = "Trade"
"""The column holding a strong call on a rostered player's price (`MarketRead.strong`), blank for any other."""

FORM_COLUMN = "Form"
"""`MARKET_COLUMN` while the league takes no trades: the same calls, said as his form."""

CALL_COLUMN = "Call"
"""`MARKET_COLUMN` while the league takes no trades and a competition's own figure is already headed `FORM_COLUMN`
(the Premier League's form), so the call does not overwrite it."""

GAMES_COLUMN = "G left"
"""The column holding how many games a player has left this week, where a week holds more than one."""

VALUE_COLUMN = "Value"
"""The column holding what one game of a player is worth in the league's scoring, where a competition reads one."""

ColumnRole = Literal["player", "status", "slot", "opponent", "market", "games", "value"]
"""What a column is, for the few a table renders as more than text. A column with a role reads as words, even one
with a number behind it to sort by."""

_ROLES: dict[str, ColumnRole] = {
    PLAYER_COLUMN: "player",
    STATUS_COLUMN: "status",
    SLOT_COLUMN: "slot",
    OPPONENT_COLUMN: "opponent",
    MARKET_COLUMN: "market",
    FORM_COLUMN: "market",
    CALL_COLUMN: "market",
    GAMES_COLUMN: "games",
    VALUE_COLUMN: "value",
}


class PlayerCard(BaseModel):
    """A player as a row in a roster table.

    `columns` is the competition's own vocabulary — the Premier League sends
    Price and xPts, the NFL sends Slot — so a client renders whatever keys
    arrive rather than being taught each one. What sits beside it is what a
    table needs and a column should not be: an identifier to open, and whether
    he will play.
    """

    player_id: str
    club: str = Field(
        default="",
        description="His club, abbreviated as the platform does, whatever a column calls it: what a club filter reads.",
    )
    columns: dict[str, str]
    values: dict[str, float] = Field(
        default_factory=dict,
        description=(
            "The number behind a formatted column, for the columns that have one — "
            "'Price' reads '£15.5m' and sorts as 15.5. Sorting the string instead puts "
            "£9.0m above £15.5m, and parsing it back means teaching every client each "
            "competition's units."
        ),
    )
    ruled_out: bool = Field(
        default=False,
        description=(
            "Whether his status means he will not play, rather than that he might not — "
            "decided by the provider, which knows its platform's words for it."
        ),
    )
    notes: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "A cell's fuller reading, by column, where the cell abbreviates it — 'Bowers Q' reads "
            "'Without Brock Bowers (TE, Q): 6.10/game in 3 games · 8.60 with'. Shown as its tooltip."
        ),
    )

    tones: dict[str, Tone] = Field(
        default_factory=dict,
        description=(
            "A cell's tone, by column, where it has one other than neutral — an Opponent cell good against a "
            "soft defense. The cell's text says the same, for anyone who cannot see the color."
        ),
    )
    lineup: Lineup | None = Field(
        default=None,
        description="Where his manager's lineup has him: starting, on the bench, or in a reserve slot (IR, IL) that "
        "costs no roster spot. Null off a roster, or where the platform does not say.",
    )
    folded: list[str] = Field(
        default_factory=list,
        description=(
            "Columns a compact table may tuck behind a toggle: the per-stat figures a headline column already "
            "weighs, such as a category league's nine categories beside its Value. Empty where every column leads."
        ),
    )
    folded_over: str = Field(
        default="",
        description="What the `folded` figures cover, as a heading says it: 'Last 30 days, a game'. Their window "
        "differs from the drawer's season line, so a table says which it shows. Empty where nothing is folded.",
    )
    expected_return: ExpectedReturn | None = Field(
        default=None,
        description="When he is due back, as the injury source estimates it; null for a player it does not list as hurt.",
    )
    market: MarketRead | None = Field(
        default=None,
        description="Whether his price is one to sell high, hold or buy low, and the figures it rests on; null where "
        "too few games are read.",
    )
    dependence: RoleDependence | None = Field(
        default=None,
        description="The teammate his numbers hang on most, where one is hurt or lately sat out: his row's chip.",
    )
    dependences: list[RoleDependence] = Field(
        default_factory=list,
        description="Every teammate his numbers hang on, `dependence` first: what a calendar of returns lists him under.",
    )
    pickup: Pickup | None = Field(
        default=None,
        description=(
            "On the wire: whether an add of him would be a streamer or a keeper, by the rule the to-do list's "
            "pickups follow (`pickups.term`); null off the wire, or where his value cannot be read."
        ),
    )
    claim: ClaimWindow | None = Field(
        default=None,
        description="On the wire: when a claim on him clears and the games it misses, where he is on waivers.",
    )
    this_week: Stat | None = Field(
        default=None,
        description=(
            "On the wire, where a week is one game or a gameweek's fixtures: whether he plays and what he is projected "
            "for — 'vs BUF' and '12.4 proj', 'Bye', 'Double' and '9.2 xP' — toned warning where he plays nothing and "
            "good for a double. Null where the competition says it in its columns (games left, value) instead."
        ),
    )
    standing: dict[str, float] = Field(
        default_factory=dict,
        description=(
            "On the wire and on a roster: how far he sits from the week's pool in each category the league scores, in the pool's spread and "
            "signed so more helps — a percentage by its impact on a team's rate (his rate's gap to the pool's, times "
            "his attempts a game), so a high rate on few shots does not outrank a good one on many. Empty where the "
            "competition reads none; a ranking by your needs then reads the column's own figure."
        ),
    )
    helps: list[str] = Field(
        default_factory=list,
        description=(
            f"On a wire ranked by your needs ({NEEDS_SORT!r}): the categories, or positions, you are short of that he "
            "gives more of than the rest of it, most first. Empty otherwise."
        ),
    )
    as_of: datetime | None = Field(
        default=None,
        description=(
            "When the platform printed the figures on this row, aware UTC, where a stored copy older than it stays "
            "fresh is all there is: the page dates them. Null for a row read fresh."
        ),
    )
    range: ScoreRange | None = Field(
        default=None,
        description=(
            "On the wire: his week's floor, median and ceiling, started at his best, as the week's simulation played "
            "it. Null where the page was not simulated, or he could not start."
        ),
    )

    @computed_field(
        description="The columns a table renders as more than text, by what they hold — so no client matches names."
    )
    @property
    def roles(self) -> dict[str, ColumnRole]:
        # A Form with a number behind it is the competition's own figure, not a call said as form.
        return {
            column: _ROLES[column]
            for column in self.columns
            if column in _ROLES and not (column == FORM_COLUMN and column in self.values)
        }


FIT_COLUMN = "Fits"
"""The column where a provider says how a player fits your lineup: the inbound
side places the chance of winning beside it."""


class StatGroup(BaseModel):
    """A handful of related figures under a heading.

    Twenty numbers in one list is a wall; the same twenty under "This week",
    "Season" and "Set pieces" can be read without looking for anything.
    """

    title: str
    stats: list[Stat] = Field(default_factory=list)
    note: str = Field(default="", description="What the heading says about the group as a whole: '2 available'.")
    tab: str = Field(
        default="",
        description="Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.",
    )


NOT_APPLICABLE = "N/A"
"""What a cell reads where a period has no answer at all.

Part of the contract rather than a formatting choice: a nought is an answer and
this is the absence of one. Sent with every table as `StatTable.absent`, so a
client dims it without keeping its own copy of the string.
"""


class StatRow(BaseModel):
    """One line of a table across every column: a measure over the periods, or a game over the measures."""

    label: str
    values: list[str] = Field(
        description=(
            f"One per column, in the same order. {NOT_APPLICABLE!r} where that column has no "
            "answer — distinct from '0', which is an answer."
        )
    )
    tone: Tone = "neutral"
    better: Better | None = Field(default=None, description="Which way this measure improves; null where it does not.")
    best: list[int] = Field(
        default_factory=list,
        description=(
            "The cells holding the best figure, by index — set only on a comparison, and only where at "
            "least two figures compare and they differ."
        ),
    )


class StatTable(BaseModel):
    """Figures on a grid, so they can be read across as well as down.

    A stack of per-season groups makes you hold last year's goals in your head
    while you scroll to this year's. A table puts them on one line, which is
    the whole reason anybody looks at more than one season — and a game log is
    the same grid turned the other way, a game to a row and a measure to a column.
    """

    title: str
    tab: str = Field(
        default="",
        description="Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.",
    )
    columns: list[str] = Field(
        description=(
            "Column headings, the subject first: periods newest first, ['2026/27', '2025/26'], "
            "or measures, ['Pts', 'Snaps', 'Car']."
        )
    )
    rows: list[StatRow] = Field(default_factory=list)
    absent: str = Field(
        default=NOT_APPLICABLE,
        description="What a cell reads where its column has no answer, so a client can tell it from a figure.",
    )


class ProjectionRecord(BaseModel):
    """How one source's projections of a player held up over his recent games: what his projection is read with."""

    source: str = Field(description="Whose projections: 'Sleeper'.")
    games: int = Field(description="His recent games the source projected, the record is read over.")
    miss: float = Field(description="How far his score fell from the projection, either way, a game: in points.")
    lean: float = Field(
        description="His points over those games against what was projected, less one: +0.12 ran 12% over."
    )


class Headline(BaseModel):
    """The newest story about a player: what it says, where to read it, and when, so its age reads."""

    text: str
    url: str = ""
    published: datetime = Field(description="When it was published, aware UTC.")


class PlayerDetail(BaseModel):
    """Everything worth knowing about one player, on demand.

    Fetched when someone asks rather than carried by every row: the interesting
    numbers differ per competition and there are a dozen of them, which is a table
    nobody can read attached to a payload nobody needs.
    """

    player_id: str
    name: str
    position: str
    team: str = Field(description="The club as a table spells it: 'DET', 'TOT'.")
    team_name: str = Field(
        default="",
        description=(
            "The same club in full — 'Detroit Lions', 'Tottenham Hotspur'. A drawer has room "
            "for the name a person would say, where a column has room for three letters. "
            "Empty falls back to `team` rather than leaving the line blank."
        ),
    )
    team_logo_url: str = Field(
        default="",
        description="The club's crest on the platform's own CDN, or empty where it has none.",
    )
    headline: str = Field(
        default="",
        description=(
            "The one figure this player is judged on, bare — '22.3', not '22.3 proj pts'. "
            "Empty when there is none, which is not the same as zero."
        ),
    )
    headline_label: str = Field(
        default="",
        description=(
            "What that figure is: 'projected this week', 'xPts this week'. When `headline` is "
            "empty this stands alone and says why there is no figure, so it reads as a sentence "
            "rather than as a number that failed to arrive."
        ),
    )
    note: str = Field(
        default="",
        description=(
            "Injury or availability news, in words — 'Out', 'Questionable', FPL's own sentence — never a "
            "platform's bare code, which alone in a header reads as a figure ('O' as zero)."
        ),
    )
    note_date: str = Field(
        default="",
        description=(
            "The day `note` was published or last updated, as '22 Nov', so an old note reads as old; empty where "
            "its source gives no time."
        ),
    )
    url: str = Field(
        default="",
        description="This player on the platform's own site, where one exists.",
    )
    image_url: str = Field(
        default="",
        description=(
            "Portrait on the platform's own CDN, or empty where that competition has none. "
            "A URL rather than bytes: it is the client that has a cache for it."
        ),
    )
    expected_return: ExpectedReturn | None = Field(
        default=None,
        description="When he is due back, as the injury source estimates it; null for a player it does not list as hurt.",
    )
    dependences: list[RoleDependence] = Field(
        default_factory=list,
        description="Each teammate his numbers hang on, the one that matters most first; empty where none is hurt or out.",
    )
    tone: Tone = "neutral"
    rank: str = Field(
        default="",
        description="Where he ranks at his position this season: 'WR12'. Empty before he has played.",
    )
    track_record: list[ProjectionRecord] = Field(
        default_factory=list,
        description="Each projection source's recent record on him, where past projections were kept: empty otherwise.",
    )
    market: MarketRead | None = Field(
        default=None,
        description="The call on his price, as his roster row makes it; null for a player nobody holds or too few games.",
    )
    available: bool = Field(
        default=False,
        description="Whether nobody in this league holds him, so he can be added or claimed; false where unknown.",
    )
    owner: str = Field(
        default="",
        description=(
            "Whose roster he is on in this league — a team's name, or 'Free agent'. Empty where "
            "the league has no such thing, as in FPL, where any number of managers can hold one player."
        ),
    )
    owner_id: str = Field(
        default="",
        description="The team holding him by the platform's identifier, as a table row carries it; empty for nobody's "
        "or where unknown.",
    )
    playoff_run: PlayoffRun | None = Field(
        default=None,
        description="His club's schedule over the league's playoff periods left; None where none is left or read.",
    )
    tabs: list[str] = Field(
        default_factory=list,
        description=(
            "The drawer's tabs in the order shown, by the names its groups and tables carry. "
            "Empty is one page of everything, in the order sent."
        ),
    )
    groups: list[StatGroup] = Field(default_factory=list)
    tables: list[StatTable] = Field(
        default_factory=list,
        description="Comparisons across periods, which a list of groups cannot show.",
    )
    moves: list[ActivityRow] = Field(
        default_factory=list,
        description="Each league move he was part of, oldest first, as the league's activity shows it.",
    )
    moves_tab: str = Field(default="", description="Which tab his moves sit in, by name; empty for the first.")
    latest: Headline | None = Field(
        default=None,
        description=(
            "His newest headline, shown under the verdict; null where none was read here. Where his news is a "
            "deferred tab, that tab's answer carries it."
        ),
    )
    news_tab: str = Field(
        default="",
        description="Which tab his news sits in, by name; empty where he has no news tab.",
    )
    deferred: list[str] = Field(
        default_factory=list,
        description=(
            "Tabs whose sections are read only when opened, each from the player's tab route: they cost a "
            "request the rest of the drawer does not. Offered whether or not they turn out to hold anything."
        ),
    )


MAX_COMPARED = 4
"""The most players one comparison holds: past four, the columns stop fitting a screen."""


class PlayerComparison(BaseModel):
    """Players side by side: who each is, and the figures they share on one grid."""

    players: list[PlayerDetail] = Field(
        description="Each player's header, in the order asked: name, club, the one figure, owner. No groups or tables."
    )
    tables: list[StatTable] = Field(
        description=(
            "One per heading the measures came under — 'Week 11', 'Projected line', '2026 season' — each a row "
            "per measure and a column per player, in the order of `players`."
        )
    )


class PlayerRef(BaseModel):
    """A player found by name, enough to tell him from another and to open him."""

    player_id: str
    name: str
    detail: str = Field(default="", description="Position, club and owner: 'WR · DAL · Rival'.")


class Untouchables(BaseModel):
    """The players on your roster you will not let go, in one league, by id.

    The manager's own judgement, which no figure here can overrule: none of
    them is ever named as a drop, given away in a trade idea, or sold.
    """

    player_ids: list[str] = Field(default_factory=list)


class UntouchableMark(BaseModel):
    """Marking one player untouchable, or clearing the mark, as the page sends it."""

    player_id: str = Field(min_length=1)
    untouchable: bool
