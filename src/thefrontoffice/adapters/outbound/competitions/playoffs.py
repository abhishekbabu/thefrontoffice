"""A player's run over the league's fantasy playoff periods, read alike in every competition.

What a stash, a defense or a deadline trade is for is the weeks that decide the
title. Each competition says what its periods are, how many games his club
plays in each, and how soft each game is at his position (`matchup_factor`);
this weighs them into one figure against a typical club's run, and sets it on a
list of players as one column.
"""

from collections.abc import Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions.matchups import MATCHUP_SWING
from thefrontoffice.domain.models import OPPONENT_COLUMN, PlayerCard, PlayoffPeriod, PlayoffRun, Tone

PLAYOFFS_COLUMN = "Playoffs"
"""How kind his club's fantasy playoff periods are to his position: more games, softer ones, or both."""


def run(periods: Sequence[PlayoffPeriod], softness: Sequence[float], usual: float, summary: str) -> PlayoffRun | None:
    """His run over `periods`: each of his club's games over them weighed by its `softness` (a `matchup_factor`, 1
    for an even game), summed, against the `usual` games a club plays over the same periods. None for no periods.
    """
    if not periods:
        return None
    return PlayoffRun(
        periods=list(periods),
        games=sum(p.games for p in periods),
        strength=sum(softness) / usual if usual > 0 else 1.0,
        summary=summary,
    )


def outplays(pickup: PlayoffRun, drop: PlayoffRun | None) -> bool:
    """Whether `pickup`'s run beats `drop`'s on schedule alone: no fewer games, and a stronger run by a half-swing
    (more games, softer ones, or both); any run with games beats an open spot's (`drop` None)."""
    if drop is None:
        return pickup.games > 0
    return pickup.games >= drop.games and pickup.strength >= drop.strength + MATCHUP_SWING / 2


def tone(found: PlayoffRun) -> Tone:
    """Good a half-swing above a usual run, a warning a half-swing below: a playoff bye or a short schedule."""
    if found.strength >= 1 + MATCHUP_SWING / 2:
        return "good"
    if found.strength <= 1 - MATCHUP_SWING / 2:
        return "warning"
    return "neutral"


def with_runs(rows: Sequence[PlayerCard], runs: Mapping[str, PlayoffRun], brief: bool = False) -> list[PlayerCard]:
    """Each row with his run in `PLAYOFFS_COLUMN` after the opponent, sorted by its strength, each period on hover;
    unchanged where he has none. `brief` cells say his games alone, "11 g", the summary joining the periods on hover:
    a summary that is all counts ("11 games · usual 11") is too wide for a roster beside the rail."""
    out = []
    for row in rows:
        found = runs.get(row.player_id)
        if found is None:
            out.append(row)
            continue
        shade = tone(found)
        out.append(
            row.model_copy(
                update={
                    "columns": after(
                        row.columns, OPPONENT_COLUMN, PLAYOFFS_COLUMN, f"{found.games} g" if brief else found.summary
                    ),
                    "values": {**row.values, PLAYOFFS_COLUMN: found.strength},
                    "notes": {
                        **row.notes,
                        PLAYOFFS_COLUMN: " · ".join(
                            [*([found.summary] if brief else []), *(_period(p) for p in found.periods)]
                        ),
                    },
                    "tones": {**row.tones, **({PLAYOFFS_COLUMN: shade} if shade != "neutral" else {})},
                }
            )
        )
    return out


def _period(period: PlayoffPeriod) -> str:
    """'W15 @ KC, 3rd-toughest', or 'W16 bye'."""
    return " ".join(part for part in (period.label, period.detail) if part)


def after(columns: Mapping[str, str], anchor: str, key: str, value: str) -> dict[str, str]:
    """The columns with one more placed just after `anchor`, or last where there is none."""
    out: dict[str, str] = {}
    for name, cell in columns.items():
        out[name] = cell
        if name == anchor:
            out[key] = value
    out.setdefault(key, value)
    return out
