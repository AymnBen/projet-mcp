"""Client MCP authentifié : lecture et simulations, jamais d'écriture réelle."""
import json
import os
import re
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from assistant.config import BASE_DIR

load_dotenv(BASE_DIR / '.env')


class MCPClientError(RuntimeError):
    """Erreur de communication ou de sécurité MCP."""


SERVERS = {
    'kubernetes_read': {'url': 'http://127.0.0.1:8001/mcp', 'token_env': 'MCP_READ_KEY'},
    'kubernetes_write': {
    'url': f"http://127.0.0.1:{int(os.getenv('MCP_WRITE_PORT', '8002'))}/mcp",
    'token_env': 'MCP_WRITE_KEY'
},
    'minio': {'url': 'http://127.0.0.1:8003/mcp', 'token_env': 'MCP_MINIO_KEY'},
}
ALLOWED_READ_TOOLS = {
    'kubernetes_read': {
        'list_pods': {'namespace'},
        'describe_deployment': {'name', 'namespace'},
        'get_logs': {'pod_name', 'namespace', 'tail_lines', 'container'},
        'get_events': {'namespace'},
    },
    'minio': {
        'list_buckets': set(),
        'list_objects': {'bucket_name', 'prefix'},
        'get_model_versions': {'bucket_name'},
        'get_model_metadata': {'version', 'bucket_name'},
        'create_presigned_url': {'version', 'file_name', 'bucket_name', 'expires_hours'},
    },
}
ALLOWED_PREVIEW_TOOLS = {
    'kubernetes_write': {
        'scale_deployment': {'name', 'replicas', 'namespace'},
        'restart_rollout': {'name', 'namespace'},
        'rollback': {'name', 'revision', 'namespace'},
    },
    'minio': {
        'promote_model': {'source_version', 'target_version', 'dry_run', 'bucket_name'},
    },
}
ALLOWED_TOOLS = {
    server: {**ALLOWED_READ_TOOLS.get(server, {}), **ALLOWED_PREVIEW_TOOLS.get(server, {})}
    for server in SERVERS
}
EXPECTED_RESULT_TYPES = {
    'list_pods': list, 'describe_deployment': dict, 'get_logs': str, 'get_events': list,
    'list_buckets': list, 'list_objects': list, 'get_model_versions': list,
    'get_model_metadata': dict, 'create_presigned_url': dict,
    'scale_deployment': dict, 'restart_rollout': dict, 'rollback': dict, 'promote_model': dict,
}


def is_preview(server: str, name: str) -> bool:
    return name in ALLOWED_PREVIEW_TOOLS.get(server, {})


def decode_json(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        raise MCPClientError('Le serveur a retourne un contenu JSON invalide.') from None


def normalize_result(result: Any, tool_name: str) -> Any:
    if result.is_error:
        raise MCPClientError(f'Erreur MCP pour {tool_name}.')
    data = result.structured_content
    if data is not None:
        if isinstance(data, dict) and set(data) == {'result'}:
            data = data['result']
        if tool_name != 'get_logs':
            data = decode_json(data)
    else:
        texts = [block.text for block in result.content if getattr(block, 'type', None) == 'text']
        if tool_name == 'get_logs':
            if not texts:
                raise MCPClientError('Aucun resultat textuel pour les logs.')
            data = '\n'.join(texts)
        else:
            if not texts:
                # Ne pas inventer un résultat vide si le serveur n'a rien renvoyé.
                raise MCPClientError('Aucun resultat exploitable retourne.')
            values = [decode_json(value) for value in texts]
            data = values[0] if len(values) == 1 else values
    if isinstance(data, dict) and 'error' in data:
        raise MCPClientError(f'Erreur metier retournee par {tool_name}.')
    if isinstance(data, list) and any(isinstance(x, dict) and 'error' in x for x in data):
        raise MCPClientError(f'Erreur metier retournee par {tool_name}.')
    if tool_name in {'list_pods', 'get_events'} and isinstance(data, dict):
        data = [data]
    expected = EXPECTED_RESULT_TYPES.get(tool_name)
    if expected is not None and not isinstance(data, expected):
        raise MCPClientError(f'Format de resultat inattendu pour {tool_name}.')
    return data


def _name(value, label):
    if not isinstance(value, str) or len(value) > 253 or not re.fullmatch(r'[a-z0-9](?:[-a-z0-9.]*[a-z0-9])?', value):
        raise MCPClientError(f'{label} invalide.')
    return value


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise MCPClientError(f'{label} invalide (entre {low} et {high}).')
    return value


def _version(value):
    if not isinstance(value, str) or '..' in value or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', value):
        raise MCPClientError('Version du modele invalide.')
    return value


def _path(value, allow_empty=False):
    if (not isinstance(value, str) or (not value and not allow_empty) or '..' in value
        or value.startswith('/') or '\\' in value or any(ord(c) < 32 for c in value)):
        raise MCPClientError('Chemin d objet non autorise.')
    return value


class MCPClient:
    def __init__(self, server_name: str):
        if server_name not in SERVERS:
            raise MCPClientError('Serveur MCP inconnu.')
        self.server_name = server_name
        self.url = SERVERS[server_name]['url']
        self.token_env = SERVERS[server_name]['token_env']

    @asynccontextmanager
    async def _connection(self):
        token = os.getenv(self.token_env)
        if not token or not token.strip():
            raise MCPClientError(f'Variable manquante : {self.token_env}')
        async with httpx2.AsyncClient(
            headers={'Authorization': f'Bearer {token}'},
            timeout=httpx2.Timeout(30.0, read=60.0),
            trust_env=False, follow_redirects=False,
        ) as http_client:
            transport = streamable_http_client(self.url, http_client=http_client)
            async with Client(transport) as client:
                yield client

    async def list_tools(self) -> list[dict[str, Any]]:
        tools, cursor, seen = [], None, set()
        try:
            async with self._connection() as client:
                while True:
                    result = await client.list_tools() if cursor is None else await client.list_tools(cursor=cursor)
                    for tool in result.tools:
                        tools.append({
                            'server': self.server_name, 'name': tool.name,
                            'description': tool.description or '', 'input_schema': tool.input_schema,
                            'allowed': tool.name in ALLOWED_TOOLS[self.server_name],
                            'preview_only': is_preview(self.server_name, tool.name),
                        })
                    cursor = result.next_cursor
                    if cursor is None:
                        break
                    if cursor in seen:
                        raise MCPClientError('Pagination MCP invalide.')
                    seen.add(cursor)
            return tools
        except MCPClientError:
            raise
        except Exception as error:
            raise MCPClientError(f'Decouverte impossible sur {self.server_name} ({type(error).__name__}).') from None

    def _validate_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool_name, str) or tool_name not in ALLOWED_TOOLS[self.server_name]:
            raise MCPClientError('Outil non autorise.')
        if not isinstance(arguments, dict):
            raise MCPClientError('Les arguments doivent etre un dictionnaire.')
        validated = arguments.copy()
        if set(validated) - ALLOWED_TOOLS[self.server_name][tool_name]:
            raise MCPClientError('Argument non autorise.')
        if self.server_name.startswith('kubernetes_'):
            if validated.get('namespace', 'default') != 'default':
                raise MCPClientError('Namespace non autorise.')
            validated['namespace'] = 'default'
            if tool_name == 'describe_deployment' or self.server_name == 'kubernetes_write':
                _name(validated.get('name'), 'Deployment')
            if self.server_name == 'kubernetes_write' and validated['name'] != 'bc-api':
                raise MCPClientError('Seul bc-api est autorise en simulation WRITE.')
            if tool_name == 'get_logs':
                _name(validated.get('pod_name'), 'Pod')
                validated['tail_lines'] = _integer(validated.get('tail_lines', 50), 1, 200, 'tail_lines')
                if validated.get('container') is not None:
                    _name(validated['container'], 'Conteneur')
            if tool_name == 'scale_deployment':
                _integer(validated.get('replicas'), 0, 10, 'replicas')
            if tool_name == 'rollback':
                _integer(validated.get('revision'), 1, 2**31 - 1, 'revision')
        else:
            if tool_name != 'list_buckets':
                if validated.get('bucket_name', 'models') != 'models':
                    raise MCPClientError('Bucket non autorise.')
                validated['bucket_name'] = 'models'
            if tool_name == 'list_objects':
                validated['prefix'] = _path(validated.get('prefix', ''), allow_empty=True)
            if tool_name in {'get_model_metadata', 'create_presigned_url'}:
                _version(validated.get('version'))
            if tool_name == 'create_presigned_url':
                _path(validated.get('file_name'))
                validated['expires_hours'] = _integer(validated.get('expires_hours', 1), 1, 24, 'expires_hours')
            if tool_name == 'promote_model':
                source = _version(validated.get('source_version'))
                target = _version(validated.get('target_version'))
                if source == target:
                    raise MCPClientError('Source et destination identiques.')
                if validated.get('dry_run', True) is not True:
                    raise MCPClientError('Execution reelle interdite via MCP.')
                validated['dry_run'] = True
        return validated

    def _validate_read_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool_name, str) or tool_name not in ALLOWED_READ_TOOLS.get(self.server_name, {}):
            raise MCPClientError('Outil de lecture non autorise.')
        return self._validate_tool(tool_name, arguments)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Exécute une lecture ou une simulation autorisée, jamais une écriture réelle."""
        validated = self._validate_tool(tool_name, arguments)
        preview = is_preview(self.server_name, tool_name)
        try:
            async with self._connection() as client:
                result = await client.call_tool(tool_name, validated)
        except MCPClientError:
            raise
        except Exception as error:
            raise MCPClientError(f'Echec appel MCP sur {self.server_name} ({type(error).__name__}).') from None
        data = normalize_result(result, tool_name)
        if preview and (not isinstance(data, dict) or data.get('dry_run') is not True):
            raise MCPClientError('Le serveur ne confirme pas le mode dry-run.')
        return {'server': self.server_name, 'tool': tool_name, 'arguments': validated,
                'success': True, 'preview_only': preview, 'data': data}

    async def call_read_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Compatibilité avec le client de lecture de la personne 3."""
        return await self.call_tool(tool_name, self._validate_read_tool(tool_name, arguments))


async def discover_all_tools(allowed_only: bool = False) -> list[dict[str, Any]]:
    all_tools = []
    for server in SERVERS:
        tools = await MCPClient(server).list_tools()
        all_tools.extend(t for t in tools if not allowed_only or t['allowed'])
    return all_tools
