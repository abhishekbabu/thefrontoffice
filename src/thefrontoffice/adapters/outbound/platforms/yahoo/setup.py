"""How to set up each way Yahoo can be read, in Yahoo's own terms, for Settings to show under the way chosen."""

from datetime import datetime

from thefrontoffice.domain.models import SessionStatus, SyncMethod

API_HOST = "pub-api-ro.fantasysports.yahoo.com"
"""The host whose requests carry the session cookie a signed-in Yahoo Fantasy page sends."""


def _session(mode: str, session: SessionStatus | None, renews: bool) -> SyncMethod:
    """The session cookie: taken from Ardia where it can be, copied by hand where it cannot."""
    expired = session is not None and session.expired
    refused = "Yahoo refused the cookie. " + (
        "Sign in to Yahoo Fantasy in Ardia, then refresh." if renews else "Paste a fresh one."
    )
    from_browser = SyncMethod(
        mode="session",
        title="Session cookie",
        note="Take the cookie from Ardia, signed in to Yahoo Fantasy there. It also renews itself when Yahoo refuses one.",
        renew="Refresh from Ardia",
        lead="Or copy it by hand:",
    )
    return (from_browser if renews else SyncMethod(mode="session", title="Session cookie")).model_copy(
        update={
            "problem": refused if expired else "",
            "steps": [
                "On a Yahoo Fantasy page in Chrome or Dia, open DevTools → Network.",
                f"Pick a request to `{API_HOST}` → Request Headers → cookie, and copy the value.",
                "Paste it into YAHOO_SESSION_COOKIE above.",
            ],
            "unfinished": mode == "session" and (session is None or expired or session.fetched_at is None),
        }
    )


def methods(*, mode: str, session: SessionStatus | None, synced_at: datetime | None, renews: bool) -> list[SyncMethod]:
    """Each way Yahoo can be read, said for how reading it is going now.

    Args:
        mode: the way in use, as `YAHOO_SOURCE` reads.
        session: how reading with the session cookie is going, where Yahoo is read that way.
        synced_at: when the sync bookmark last stored anything; None before it has.
        renews: whether the session cookie can be taken from the person's browser here.
    """
    return [
        SyncMethod(mode="oauth", title="OAuth"),
        _session(mode, session, renews),
        SyncMethod(
            mode="browser",
            title="Sync bookmark",
            bookmark="Sync Yahoo",
            steps=[
                "Drag the button to your bookmarks bar.",
                "Open any Yahoo Fantasy Basketball page and click the bookmark.",
                "Allow local network access once when Chrome asks.",
            ],
            unfinished=mode == "browser" and synced_at is None,
        ),
    ]
