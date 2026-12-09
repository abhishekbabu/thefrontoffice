"""What every recorder of the API's answers shares: no network while it records.

The recorders (`record_fpl_goldens.py`, `record_goldens.py`) replay the Python app
over caches, and an answer must come from them alone: a request that reaches a
platform would record today's data, and a fixture that cannot be replayed.
"""

import os
from collections.abc import Collection, Iterator
from contextlib import contextmanager

PROXIES = ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY")
UNREACHABLE = "http://127.0.0.1:9"
"""A proxy nothing listens on: every request `requests` makes through it is refused."""


@contextmanager
def offline(reachable: Collection[str] = ()) -> Iterator[None]:
    """Every request to the network fails while inside, so an answer can only come from the fixture cache.

    Through the proxy variables `requests` honours, rather than by patching it.
    The test client is unaffected: it is handed its transport, and so reads no proxy.
    `reachable` names hosts left reachable, for a read the app keeps nowhere.
    """
    saved = {name: os.environ.get(name) for name in PROXIES}
    os.environ.update(dict.fromkeys(PROXIES[:2], UNREACHABLE))
    os.environ.pop(PROXIES[2], None)
    if reachable:
        os.environ[PROXIES[2]] = ",".join(reachable)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
