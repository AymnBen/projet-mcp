import asyncio
import json
import pytest
from assistant.web_session import WebSession
from assistant.operator_handoff import ApprovalError

class FakeAssistant:
    def __init__(self, output): self.output = output
    async def ask(self, question): return self.output

def output(preview=False):
    result = {'answer': 'test', 'events': [], 'downloads': [], 'previews': []}
    if preview:
        result['events'] = [{'tool':'scale_deployment','server':'kubernetes_write','status':'PREVIEW_OK'}]
        result['previews'] = [{'server':'kubernetes_write','tool':'scale_deployment','arguments':{'name':'bc-api','replicas':4},'data':{'deployment':'bc-api','replicas':4,'dry_run':True}}]
    else:
        result['events'] = [{'tool':'get_model_versions','server':'minio','status':'SUCCESS'}]
    return result

def run(s, preview=False): asyncio.run(s.ask(FakeAssistant(output(preview)), 'question privée'))

def test_history(tmp_path):
    p = tmp_path/'audit.jsonl'; s = WebSession(p); run(s)
    assert len(s.messages)==2 and len(s.events)==1
    row=json.loads(p.read_text()); assert row['status']=='SUCCESS'
    assert 'question privée' not in p.read_text()

def test_approve(tmp_path):
    s=WebSession(tmp_path/'audit'); run(s, True); rid=s.approvals.pending.id
    s.resolve(rid, True); assert s.command.endswith('bc-api --replicas 4')
    assert s.events[-1]['status']=='HANDOFF_AUTHORIZED'
    with pytest.raises(ApprovalError): s.resolve(rid,True)

def test_refuse(tmp_path):
    s=WebSession(tmp_path/'audit'); run(s, True); s.resolve(s.approvals.pending.id,False)
    assert s.command is None and s.events[-1]['status']=='DENIED'

def test_pending_blocks_chat(tmp_path):
    s=WebSession(tmp_path/'audit'); run(s, True)
    with pytest.raises(ApprovalError): run(s)

def test_reset_keeps_audit(tmp_path):
    p=tmp_path/'audit'; s=WebSession(p); run(s,True); s.reset()
    assert not s.messages and not s.events and s.approvals.pending is None
    assert 'DENIED' in p.read_text()

def test_signed_link_not_persisted(tmp_path):
    p=tmp_path/'audit'; s=WebSession(p); o=output(); o['downloads']=[{'url':'http://127.0.0.1:9000/models/v1/info.json?X-Amz-Signature=PRIVATE'}]
    asyncio.run(s.ask(FakeAssistant(o),'private')); assert s.downloads
    assert 'PRIVATE' not in p.read_text(); run(s); assert not s.downloads

def test_audit_unavailable(tmp_path):
    p=tmp_path/'folder'; p.mkdir(); s=WebSession(p); run(s,True)
    assert s.audit_error and s.approvals.pending is None and s.command is None

def test_wrong_id(tmp_path):
    s=WebSession(tmp_path/'audit'); run(s,True)
    with pytest.raises(ApprovalError): s.resolve('wrong',True)
    assert s.approvals.pending and s.command is None
