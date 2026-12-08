"""Whether the server is up, for a container's health check and whatever restarts it."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/api/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Answers as soon as the app serves, reading no platform: a league that is down is not a server that is.

    Left out of the schema, since the UI never asks.
    """
    return {"status": "ok"}
