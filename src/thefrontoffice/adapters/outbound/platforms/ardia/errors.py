"""Ardia's failures, as the rest of the app sees them."""

from thefrontoffice.domain.errors import PlatformError, PlatformUnavailableError


class ArdiaError(PlatformError):
    """Ardia answered, but not with what was asked."""

    platform = "Ardia"


class ArdiaUnavailableError(PlatformUnavailableError, ArdiaError):
    """Ardia is not running, or did not answer in time."""
