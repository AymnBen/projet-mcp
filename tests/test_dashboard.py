import asyncio

from assistant.dashboard import refresh_dashboard, pod_summary
from assistant.mcp_client import ALLOWED_TOOLS


class Audit:
    def __init__(self):
        self.events = []

    def record(self, tool, status, server):
        self.events.append((tool, status, server))


class FakeClient:
    def __init__(self, server):
        self.server = server

    async def list_tools(self):
        return [{'name': n, 'allowed': True} for n in ALLOWED_TOOLS[self.server]]

    async def call_read_tool(self, tool, args):
        assert (self.server, tool) in {
            ('kubernetes_read', 'list_pods'), ('minio', 'get_model_versions')}
        assert args == {}
        data = ([{'name': 'a', 'status': 'Running', 'ready': True},
                 {'name': 'b', 'status': 'Running', 'ready': False},
                 {'name': 'c', 'status': 'Pending', 'ready': False}]
                if tool == 'list_pods' else ['v1', 'v2'])
        return {'data': data}


def test_dashboard_read_only():
    audit = Audit()
    result = asyncio.run(refresh_dashboard(audit, FakeClient))
    assert all(s['status']=='OK' for s in result['servers'].values())
    assert sum(s['tools'] for s in result['servers'].values()) == 13
    assert result['versions'] == ['v1', 'v2']
    assert len(audit.events)==2
    assert all(status=='SUCCESS' for _, status, _ in audit.events)
    assert pod_summary(result['pods']) == {'total':3, 'ready':1,
        'not_ready_running':1,'states':{'Running':2, 'Pending':1}}


def test_partial_outage():
    class Offline(FakeClient):
        async def list_tools(self):
            if self.server=='minio':
                raise RuntimeError('offline')
            return await super().list_tools()
    audit = Audit()
    result = asyncio.run(refresh_dashboard(audit, Offline))
    assert result['servers']['minio']['status']=='UNAVAILABLE'
    assert result['versions'] is None
    assert result['pods'] is not None
    assert ('get_model_versions', 'FAILED', 'minio') in audit.events


def test_empty_is_not_unavailable():
    assert pod_summary(None) is None
    assert pod_summary([])['total']==0


def test_discovery_partial_and_failed_read():
    class Partial(FakeClient):
        async def list_tools(self):
            if self.server=='kubernetes_write':
                return []
            return await super().list_tools()
        async def call_read_tool(self, tool, args):
            if tool=='get_model_versions':
                return {'data': {'error':'bad'}}
            return await super().call_read_tool(tool,args)
    audit=Audit()
    result=asyncio.run(refresh_dashboard(audit, Partial))
    assert result['servers']['kubernetes_write']['status']=='PARTIAL'
    assert result['versions'] is None
    assert ('get_model_versions','FAILED','minio') in audit.events
