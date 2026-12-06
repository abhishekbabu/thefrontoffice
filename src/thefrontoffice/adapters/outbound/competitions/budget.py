"""The rations a league puts on moves, read the same way whichever platform reports them (`MoveBudget`)."""

from thefrontoffice.domain.models import MoveBudget


def adds(used: int, limit: int) -> MoveBudget:
    """A period's add limit, as what is left of it: never below none, however far a platform's count overran."""
    return MoveBudget(kind="adds", amount=max(0, limit - used), limit=limit)


def waivers(faab: int | None, order: int) -> list[MoveBudget]:
    """A waiver budget's balance, where the league bids for claims, and the manager's place in the waiver order,
    where the platform gives one (`order` from 1); none of either where neither applies."""
    found = [] if faab is None else [MoveBudget(kind="faab", amount=max(0, faab))]
    return found + ([MoveBudget(kind="priority", amount=order)] if order > 0 else [])


def transfers(free: int, hit: int, *, chip: str | None = None) -> MoveBudget:
    """Free transfers banked, and the points each one past them costs — none while `chip` makes them all free."""
    return MoveBudget(kind="transfers", amount=free, hit=0 if chip else hit, chip=chip)


def chips(names: list[str]) -> list[MoveBudget]:
    """The chips still to play, by name; none where every one is spent."""
    return [MoveBudget(kind="chips", amount=len(names), chips=names)] if names else []
