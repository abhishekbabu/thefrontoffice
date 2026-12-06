"""The week's contest as margins (`Contest`), read off the week and the forecast already made of it.

Keyed on how the week is scored, never on the sport: a matchup simulated
category by category is a categories contest, any other a points one. Nothing
is simulated again — each category's chance and median figure are the
forecast's, the moves are the to-do list's — so the margins a page shows and
the chances the list was ranked on are one reading.
"""

from thefrontoffice.domain.models import (
    Action,
    CategoryLine,
    Contest,
    ContestLine,
    ContestMove,
    Forecast,
    MatchupInput,
    Side,
    Summary,
    locked,
    standing,
)


def contest(summary: Summary, forecast: Forecast, matchup: MatchupInput) -> Contest:
    """The week `forecast` played out, as margins, with the moves on `summary`'s list that turn one."""
    actions = [a for a in summary.actions or [] if a.mark.hidden is None]
    games = {"games_mine": games_left(summary.mine), "games_theirs": games_left(summary.opponent)}
    if matchup.categories is None:
        return Contest(format="points", win=forecast.win, margin=forecast.margin, moves=_points_moves(actions), **games)
    printed = {line.name: line for line in summary.categories}
    lines = [
        _line(category.name, printed.get(category.name), forecast, category.places)
        for category in matchup.categories.categories
        if category.name in forecast.categories
    ]
    turnable = {line.name for line in lines if line.standing == "close" and not line.locked}
    return Contest(
        format="categories",
        win=forecast.win,
        margin=forecast.margin,
        lines=lines,
        moves=_category_moves(actions, turnable),
        **games,
    )


def chase_or_concede(forecast: Forecast, matchup: MatchupInput) -> Action | None:
    """In a categories week, the categories to concede — lost or settled — and the close ones to chase, as one
    to-do item; None in a points week, or where nothing is close or nothing is gone.

    Read off the forecast alone, so the item is the same however the list around it is ranked or marked.
    """
    if matchup.categories is None:
        return None
    chances = [
        (c.name, forecast.categories[c.name]) for c in matchup.categories.categories if c.name in forecast.categories
    ]
    chase = [(name, win) for name, win in chances if standing(win) == "close" and not locked(win)]
    concede = [(name, win) for name, win in chances if standing(win) == "lost"]
    if not chase or not concede:
        return None
    return Action(
        kind="waiver",
        urgency="soon",
        key=f"contest:chase:{_names(chase)}:concede:{_names(concede)}",
        title=f"Chase {_names(chase)}; concede {_names(concede)}",
        reason=f"Close: {_odds(chase)} to win. Gone: {_odds(concede)}. Streams weigh the close ones.",
    )


def _names(found: list[tuple[str, float]]) -> str:
    return ", ".join(name for name, _ in found)


def _odds(found: list[tuple[str, float]]) -> str:
    return ", ".join(f"{name} {win:.0%}" for name, win in found)


def games_left(side: Side | None) -> int | None:
    """The games a side's lineup has still to play this period: the starts its slots can seat where the provider
    counts them (`Side.starts_left`), else its rows' games summed (`Spot.games_left`); None where nothing says."""
    if side is not None and side.starts_left is not None:
        return side.starts_left
    counts = [spot.games_left for spot in side.lineup if spot.games_left is not None] if side else []
    return sum(counts) if counts else None


def _line(name: str, printed: CategoryLine | None, forecast: Forecast, places: int | None) -> ContestLine:
    win = forecast.categories[name]
    ends = forecast.projected.get(name)
    return ContestLine(
        name=name,
        mine=printed.mine if printed else "",
        theirs=printed.theirs if printed else "",
        projected_mine=figure(ends[0], places) if ends else "",
        projected_theirs=figure(ends[1], places) if ends else "",
        win=win,
        standing=standing(win),
        locked=locked(win),
    )


def figure(value: float, places: int | None) -> str:
    """A category's figure as a league prints it: a whole number, or a percentage to `places` without its
    leading nought ('.478')."""
    if places is None:
        return f"{value:.0f}"
    text = f"{value:.{places}f}"
    return text[1:] if text.startswith("0.") else text


def _category_moves(actions: list[Action], turnable: set[str]) -> list[ContestMove]:
    """Each move that pushes a close, unsettled category your way, the one turning most first."""
    moves = [
        ContestMove(key=a.key or a.title, title=a.title, flips=flips, win_change=a.win_change, day=a.day)
        for a in actions
        if (flips := [name for name in a.swings if name in turnable])
    ]
    return sorted(moves, key=lambda m: -len(m.flips))


def _points_moves(actions: list[Action]) -> list[ContestMove]:
    """Each move that raises the chance of winning, by how much, most first."""
    moves = [
        ContestMove(key=a.key or a.title, title=a.title, win_change=a.win_change, day=a.day)
        for a in actions
        if a.win_change is not None and a.win_change > 0
    ]
    return sorted(moves, key=lambda m: -(m.win_change or 0.0))
