"""Tests for the domain exception hierarchy and its messages."""

from thefrontoffice.domain.errors import (
    AIUnavailableError,
    PlayerNotFoundError,
    TeamNotFoundError,
    TradeParseError,
)


def test_team_not_found_names_the_league() -> None:
    e = TeamNotFoundError("Dunder Mifflin")
    assert "Dunder Mifflin" in str(e)
    assert e.league_name == "Dunder Mifflin"


def test_team_not_found_by_id_names_the_team_not_a_league() -> None:
    e = TeamNotFoundError(team_id="7")
    assert "7" in str(e) and "of yours" not in str(e)
    assert e.team_id == "7"


def test_every_error_a_request_can_raise_names_its_condition() -> None:
    """`"error"` names only a failure that never reached the server; every class a request raises has its own."""
    from thefrontoffice.domain import errors

    def subclasses(cls: type[errors.FrontOfficeError]) -> list[type[errors.FrontOfficeError]]:
        return [cls, *(sub for direct in cls.__subclasses__() for sub in subclasses(direct))]

    served = [cls for cls in subclasses(errors.FrontOfficeError) if cls.__module__.startswith("thefrontoffice.")]
    bare = {cls.__name__ for cls in served if cls.code == "error"}
    assert bare == {"FrontOfficeError", "PortInUseError", "AccountError"}


def test_player_not_found_lists_every_unresolved_name() -> None:
    e = PlayerNotFoundError(["Lebron Jamez", "Jayson Taytum"])
    assert "Lebron Jamez" in str(e)
    assert "Jayson Taytum" in str(e)
    assert e.names == ["Lebron Jamez", "Jayson Taytum"]


def test_trade_parse_error_quotes_what_was_typed() -> None:
    assert "nonsense" in str(TradeParseError("nonsense"))


def test_ai_unavailable_names_every_key_that_would_turn_it_on() -> None:
    keys = ["FIRST_API_KEY", "SECOND_API_KEY", "THIRD_API_KEY"]
    message = str(AIUnavailableError(keys))
    assert all(key in message for key in keys)


def test_ai_unavailable_names_no_key_of_its_own() -> None:
    """Which settings turn a model on is the providers' to say, not the domain's."""
    assert "_API_KEY" not in str(AIUnavailableError())
