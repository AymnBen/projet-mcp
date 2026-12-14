"""Tests du client sans Kubernetes, MinIO ou Ollama réels."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
import pytest
from assistant.mcp_client import ALLOWED_TOOLS, MCPClient, MCPClientError, normalize_result
from assistant.safety import SafetyError, validate_tool_call


def test_registry():
    assert [len(ALLOWED_TOOLS[s]) for s in ('kubernetes_read', 'kubernetes_write', 'minio')] == [4, 3, 6]


@pytest.mark.parametrize('server,tool,args', [
    ('kubernetes_read', 'get_logs', {'pod_name': 'bc-api-1'}),
    ('kubernetes_read', 'get_events', {}),
    ('kubernetes_write', 'scale_deployment', {'name': 'bc-api', 'replicas': 3}),
    ('kubernetes_write', 'restart_rollout', {'name': 'bc-api'}),
    ('kubernetes_write', 'rollback', {'name': 'bc-api', 'revision': 1}),
    ('minio', 'create_presigned_url', {'version': 'v1', 'file_name': 'info.json'}),
    ('minio', 'promote_model', {'source_version': 'v1', 'target_version': 'v-test'}),
])
def test_new_tools(server, tool, args):
    assert isinstance(MCPClient(server)._validate_tool(tool, args), dict)


@pytest.mark.parametrize('server,tool,args', [
    ('kubernetes_read', 'get_logs', {'pod_name': 'bc-api', 'tail_lines': 201}),
    ('kubernetes_read', 'get_events', {'namespace': 'kube-system'}),
    ('kubernetes_read', 'scale_deployment', {'name': 'bc-api', 'replicas': 3}),
    ('kubernetes_write', 'scale_deployment', {'name': 'bc-api', 'replicas': 3, 'dry_run': False}),
    ('kubernetes_write', 'scale_deployment', {'name': 'other', 'replicas': 3}),
    ('kubernetes_write', 'scale_deployment', {'name': 'bc-api', 'replicas': True}),
    ('kubernetes_write', 'rollback', {'name': 'bc-api', 'revision': 0}),
    ('minio', 'create_presigned_url', {'version': 'v1', 'file_name': '../secret'}),
    ('minio', 'create_presigned_url', {'version': 'v1', 'file_name': 'info.json', 'expires_hours': 25}),
    ('minio', 'promote_model', {'source_version': 'v1', 'target_version': 'v2', 'dry_run': False}),
    ('minio', 'promote_model', {'source_version': 'v1', 'target_version': 'v1'}),
    ('minio', 'list_objects', {'bucket_name': 'private'}),
])
def test_denied(server, tool, args):
    with pytest.raises(MCPClientError):
        MCPClient(server)._validate_tool(tool, args)


def test_promotion_forces_dry_run():
    args = MCPClient('minio')._validate_tool('promote_model', {'source_version': 'v1', 'target_version': 'v-test'})
    assert args['dry_run'] is True


def test_raw_logs():
    result = SimpleNamespace(is_error=False, structured_content=None,
                             content=[SimpleNamespace(type='text', text='INFO: server started\n')])
    assert normalize_result(result, 'get_logs') == 'INFO: server started\n'


def test_minio_json_error():
    result = SimpleNamespace(is_error=False, structured_content={'result': '{"error":"AccessDenied"}'}, content=[])
    with pytest.raises(MCPClientError):
        normalize_result(result, 'get_model_versions')


def test_schema_and_confirmation():
    tools = [{'server': 'kubernetes_write', 'name': 'scale_deployment', 'allowed': True,
              'input_schema': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'replicas': {'type': 'integer'}}, 'required': ['name', 'replicas']}}]
    checked = validate_tool_call('scale_deployment', {'name': 'bc-api', 'replicas': 3}, tools)
    assert checked['requires_confirmation'] and checked['preview_only']
    with pytest.raises(SafetyError):
        validate_tool_call('scale_deployment', {'name': 'bc-api', 'replicas': 3, 'unexpected': 1}, tools)


def test_preview_response_must_confirm_dry_run(monkeypatch):
    class Fake:
        async def call_tool(self, name, arguments):
            return SimpleNamespace(is_error=False, structured_content={'dry_run': False}, content=[])
    @asynccontextmanager
    async def connection(self):
        yield Fake()
    monkeypatch.setattr(MCPClient, '_connection', connection)
    with pytest.raises(MCPClientError, match='dry-run'):
        asyncio.run(MCPClient('kubernetes_write').call_tool('scale_deployment', {'name': 'bc-api', 'replicas': 3}))


def test_read_api_denies_previews():
    with pytest.raises(MCPClientError):
        asyncio.run(MCPClient('kubernetes_write').call_read_tool('restart_rollout', {'name': 'bc-api'}))
