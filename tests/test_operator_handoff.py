import pytest
from assistant.operator_handoff import ApprovalQueue, ApprovalError
import assistant.operator_handoff as handoff


def preview():
    return {'server': 'kubernetes_write', 'tool': 'scale_deployment',
            'arguments': {'name': 'bc-api', 'replicas': 4},
            'data': {'deployment': 'bc-api', 'replicas': 4, 'dry_run': True}}


def test_confirm_once():
    queue = ApprovalQueue()
    request = queue.prepare(preview())
    assert queue.resolve('CONFIRMER ' + request.id) == 'uv run python -m mcp_kubernetes.execute scale bc-api --replicas 4'
    with pytest.raises(ApprovalError):
        queue.resolve('CONFIRMER ' + request.id)


@pytest.mark.parametrize('answer', ['NON', 'CONFIRMER', 'CONFIRMER wrong', 'oui'])
def test_deny(answer):
    queue = ApprovalQueue()
    queue.prepare(preview())
    assert queue.resolve(answer) is None
    assert queue.pending is None


@pytest.mark.parametrize('field,value', [('dry_run', False), ('replicas', 8), ('deployment', 'other')])
def test_invalid_preview(field, value):
    p = preview()
    p['data'][field] = value
    with pytest.raises(ApprovalError):
        ApprovalQueue().prepare(p)


def test_forbidden_target():
    p = preview()
    p['arguments']['name'] = 'other'
    with pytest.raises(ApprovalError):
        ApprovalQueue().prepare(p)


def test_expiry(monkeypatch):
    queue = ApprovalQueue()
    monkeypatch.setattr(handoff, 'monotonic', lambda: 0)
    req = queue.prepare(preview())
    monkeypatch.setattr(handoff, 'monotonic', lambda: 300)
    with pytest.raises(ApprovalError, match='expirée'):
        queue.resolve('CONFIRMER ' + req.id)
    assert queue.pending is None


def test_promotion():
    p = {'server': 'minio', 'tool': 'promote_model',
         'arguments': {'source_version': 'v1', 'target_version': 'v4-demo'},
         'data': {'dry_run': True, 'source_version': 'v1', 'target_version': 'v4-demo'}}
    queue = ApprovalQueue()
    req = queue.prepare(p)
    assert queue.resolve('CONFIRMER ' + req.id) == 'uv run python -m mcp_minio.execute v1 v4-demo'


def test_cancel():
    queue = ApprovalQueue()
    queue.prepare(preview())
    queue.cancel()
    assert queue.pending is None


def test_restart():
    p = preview()
    p['tool'] = 'restart_rollout'
    del p['arguments']['replicas']
    del p['data']['replicas']
    queue = ApprovalQueue()
    req = queue.prepare(p)
    assert queue.resolve('CONFIRMER ' + req.id) == 'uv run python -m mcp_kubernetes.execute restart bc-api'


def test_rollback():
    p = preview()
    p['tool'] = 'rollback'
    p['arguments'] = {'name': 'bc-api', 'revision': 1}
    p['data'] = {'deployment': 'bc-api', 'revision': 1, 'dry_run': True}
    queue = ApprovalQueue()
    req = queue.prepare(p)
    assert queue.resolve('CONFIRMER ' + req.id) == 'uv run python -m mcp_kubernetes.execute rollback bc-api --revision 1'
