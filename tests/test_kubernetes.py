import pytest

from unittest.mock import MagicMock

from mcp_kubernetes import k8s_client
from mcp_kubernetes.approval import request_confirmation
from mcp_kubernetes.rate_limit import (
    RateLimiter,
    RateLimitExceeded
)


# TEST 1 - Simulation et execution reelle

@pytest.mark.parametrize("dry_run", [True, False])
def test_scale_deployment(monkeypatch, dry_run):

    v1 = MagicMock()
    apps = MagicMock()

    apps.patch_namespaced_deployment_scale \
        .return_value.spec.replicas = 5

    monkeypatch.setattr(
        k8s_client,
        "get_clients",
        lambda *args: (v1, apps)
    )

    result = k8s_client.scale_deployment(
        "bc-api", 5, dry_run=dry_run
    )

    assert result["replicas"] == 5
    assert result["dry_run"] is dry_run

    arguments = (
        apps.patch_namespaced_deployment_scale
        .call_args.kwargs
    )

    assert arguments["dry_run"] == (
        "All" if dry_run else None
    )


# TEST 2 - Nombre de replicas invalide

@pytest.mark.parametrize("replicas", [-1, 11])
def test_invalid_replicas(replicas):

    with pytest.raises(ValueError):
        k8s_client.scale_deployment(
            "bc-api", replicas
        )


# TEST 3 - Confirmation humaine

def test_confirmation(monkeypatch):

    monkeypatch.setattr(
        "builtins.input",
        lambda _: "CONFIRMER"
    )

    assert request_confirmation(
        "scale", {"replicas": 5}
    ) is True


# TEST 4 - Refus humain

def test_refusal(monkeypatch):

    monkeypatch.setattr(
        "builtins.input",
        lambda _: "NON"
    )

    assert request_confirmation(
        "scale", {"replicas": 5}
    ) is False


# TEST 5 - Rate limiting

def test_rate_limit():

    limiter = RateLimiter(
        limit=2,
        window_seconds=60
    )

    limiter.check()
    limiter.check()

    with pytest.raises(RateLimitExceeded):
        limiter.check()