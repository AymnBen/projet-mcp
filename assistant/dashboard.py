"""Lecture explicite de l'infrastructure; aucune opération d'écriture."""
import asyncio
from datetime import datetime, timezone
from collections import Counter

from assistant.mcp_client import MCPClient, ALLOWED_TOOLS


async def refresh_dashboard(session, client_factory=MCPClient):
    """Découvre les outils, puis lit les pods et versions; journalise les lectures."""
    async def inspect(server):
        try:
            client = client_factory(server)
            tools = await client.list_tools()
            names = {t['name'] for t in tools if t.get('allowed') is True}
            expected = set(ALLOWED_TOOLS[server])
            status = 'OK' if expected <= names else 'PARTIAL'
            return server, {'status': status, 'tools': len(names & expected)}
        except Exception:
            return server, {'status': 'UNAVAILABLE', 'tools': None}

    servers = dict(await asyncio.gather(*(inspect(s) for s in ALLOWED_TOOLS)))
    async def read(server, tool):
        if servers[server]['status'] == 'UNAVAILABLE':
            session.record(tool, 'FAILED', server)
            return None
        try:
            result = await client_factory(server).call_read_tool(tool, {})
            data = result['data']
            if not isinstance(data, list):
                raise ValueError('Réponse inattendue')
            if tool == 'list_pods' and not all(isinstance(x, dict) for x in data):
                raise ValueError('Pods invalides')
            if tool == 'get_model_versions' and not all(isinstance(x, str) for x in data):
                raise ValueError('Versions invalides')
            session.record(tool, 'SUCCESS', server)
            return data
        except Exception:
            session.record(tool, 'FAILED', server)
            return None

    # Chaque appel utilise le client READ existant; pas d'appel WRITE.
    pods = await read('kubernetes_read', 'list_pods')
    versions = await read('minio', 'get_model_versions')
    return {'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'servers': servers, 'pods': pods, 'versions': versions}


def pod_summary(pods):
    if pods is None:
        return None
    return {'total': len(pods),
            'ready': sum(p.get('ready') is True for p in pods),
            'not_ready_running': sum(p.get('status') == 'Running' and p.get('ready') is not True for p in pods),
            'states': dict(Counter(str(p.get('status') or 'Unknown') for p in pods))}
