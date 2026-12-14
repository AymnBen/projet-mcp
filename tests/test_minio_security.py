"""Tests isolés : pas de MinIO réel, pas de secret, pas de cluster."""
import asyncio
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from mcp_minio import security
from mcp_minio import server as api
from mcp_minio import execute


@pytest.fixture(autouse=True)
def isolated_audit(tmp_path, monkeypatch):
    monkeypatch.setattr(security, "LOG_FILE", tmp_path / "audit.jsonl")
    security.REQUESTS.clear()
    yield
    security.REQUESTS.clear()


@pytest.mark.parametrize("args", [
    ("other-bucket", ""), ("models", "../info.json"),
    ("models", "/v1/"), ("models", "v1\\info.json"),
])
def test_invalid_list_arguments(args, monkeypatch):
    client_factory = Mock()
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    assert "error" in json.loads(api.list_objects(*args))
    client_factory.assert_not_called()


@pytest.mark.parametrize("version", ["../secret", "v1/v2", ""])
def test_invalid_version(version, monkeypatch):
    client_factory = Mock()
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    assert "error" in json.loads(api.get_model_metadata(version))
    client_factory.assert_not_called()


@pytest.mark.parametrize("hours", [0, 25])
def test_invalid_expiration(hours, monkeypatch):
    client_factory = Mock()
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    assert "error" in json.loads(api.create_presigned_url("v1", "info.json", expires_hours=hours))
    client_factory.assert_not_called()


def test_real_promotion_denied_and_audited(monkeypatch):
    client_factory = Mock()
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    result = json.loads(api.promote_model("v1", "v3-test", dry_run=False))
    assert "error" in result
    client_factory.assert_not_called()
    entries = [json.loads(line) for line in security.LOG_FILE.read_text(encoding="utf-8").splitlines()]
    assert [entry["status"] for entry in entries] == ["STARTED", "DENIED"]
    assert entries[0]["request_id"] == entries[1]["request_id"]


def test_same_source_and_target_denied(monkeypatch):
    client_factory = Mock()
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    assert "error" in json.loads(api.promote_model("v1", "v1"))
    client_factory.assert_not_called()


def test_existing_destination_denied(monkeypatch):
    client = Mock()  # stat_object réussit : destination existante
    client_factory = Mock(return_value=client)
    monkeypatch.setattr(api, "create_minio_client", client_factory)
    assert "error" in json.loads(api.promote_model("v1", "v2"))
    client_factory.assert_called_once_with("read")
    client.copy_object.assert_not_called()


def test_rate_limit():
    for _ in range(30):
        security.check_rate_limit()
    with pytest.raises(ValueError, match="Rate limit"):
        security.check_rate_limit()


@pytest.mark.parametrize("authorization, expected", [
    (None, 401), (b"Bearer wrong", 401), (b"Bearer test-only", 200),
])
def test_http_authentication(authorization, expected):
    messages = []
    called = []

    async def downstream(scope, receive, send):
        called.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"OK"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    headers = [] if authorization is None else [(b"authorization", authorization)]
    middleware = api.BearerAuthMiddleware(downstream, "test-only")
    asyncio.run(middleware({"type": "http", "headers": headers}, receive, send))
    assert messages[0]["status"] == expected
    assert bool(called) is (expected == 200)


@pytest.mark.parametrize("interactive, approved", [(False, True), (True, False)])
def test_executor_never_writes_without_confirmation(interactive, approved, monkeypatch):
    monkeypatch.setattr(execute.sys, "argv", ["execute", "v1", "v3-test"])
    monkeypatch.setattr(execute.sys.stdin, "isatty", lambda: interactive)
    monkeypatch.setattr(execute, "promote_model", Mock(return_value='{"dry_run": true}'))
    monkeypatch.setattr(execute, "request_confirmation", Mock(return_value=approved))
    client_factory = Mock()
    monkeypatch.setattr(execute, "create_minio_client", client_factory)
    execute.main()
    client_factory.assert_not_called()
    entries = [json.loads(line) for line in security.LOG_FILE.read_text(encoding="utf-8").splitlines()]
    assert [entry["status"] for entry in entries] == ["PREVIEW_OK", "DENIED"]


def test_declared_policies():
    directory = Path(__file__).resolve().parents[1] / "mcp_minio" / "policies"
    def actions(filename):
        policy = json.loads((directory / filename).read_text(encoding="utf-8-sig"))
        result = set()
        for statement in policy["Statement"]:
            assert statement["Effect"] == "Allow"
            assert set(statement["Resource"]) <= {"arn:aws:s3:::models", "arn:aws:s3:::models/*"}
            result.update(statement["Action"])
        return result
    read = actions("mcp-read-policy.json")
    write = actions("mcp-write-policy.json")
    assert read == {"s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation"}
    assert write == read | {"s3:PutObject"}
