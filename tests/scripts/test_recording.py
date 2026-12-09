import os

import recording


def test_offline_points_every_request_at_a_dead_proxy_and_restores_the_environment() -> None:
    before = {name: os.environ.get(name) for name in recording.PROXIES}

    with recording.offline():
        assert os.environ["HTTPS_PROXY"] == recording.UNREACHABLE
        assert "NO_PROXY" not in os.environ

    assert {name: os.environ.get(name) for name in recording.PROXIES} == before


def test_offline_leaves_the_hosts_named_reachable() -> None:
    with recording.offline(["api.sleeper.app"]):
        assert os.environ["NO_PROXY"] == "api.sleeper.app"
