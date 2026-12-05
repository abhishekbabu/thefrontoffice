"""How current a league is, for a competition whose platform is asked as each page needs it."""

from datetime import UTC, datetime

from thefrontoffice.domain.models import Freshness


def live() -> Freshness:
    """A league read from its platform as each page asks, a copy kept only as long as it holds: current now."""
    return Freshness(session="live", as_of=datetime.now(UTC))
