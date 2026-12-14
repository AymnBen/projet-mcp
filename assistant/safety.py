"""Autorisation locale et validation JSON Schema avant un appel MCP."""
from copy import deepcopy
from typing import Any
from jsonschema import Draft202012Validator
from referencing import Registry
from assistant.mcp_client import ALLOWED_TOOLS, MCPClient, MCPClientError, is_preview


class SafetyError(RuntimeError):
    """Operation refusee par la couche de securite."""


def get_allowed_tools(discovered_tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [tool for tool in discovered_tools if isinstance(tool, dict)
            and isinstance(tool.get('server'), str) and isinstance(tool.get('name'), str)
            and tool['name'] in ALLOWED_TOOLS.get(tool['server'], {})
            and tool.get('allowed') is True]


def find_allowed_tool(tool_name: str, discovered_tools: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(tool_name, str):
        raise SafetyError('Nom d outil invalide.')
    matches = [tool for tool in get_allowed_tools(discovered_tools) if tool['name'] == tool_name]
    if len(matches) != 1:
        raise SafetyError('Outil inconnu, non autorise ou ambigu.')
    return matches[0]


def validate_arguments(arguments: dict[str, Any], schema: dict[str, Any]) -> None:
    if not isinstance(arguments, dict):
        raise SafetyError('Les arguments doivent etre un dictionnaire.')
    if not isinstance(schema, dict) or schema.get('type') != 'object':
        raise SafetyError('Schema MCP manquant ou invalide.')
    strict_schema = deepcopy(schema)
    strict_schema['additionalProperties'] = False
    try:
        Draft202012Validator.check_schema(strict_schema)
        valid = Draft202012Validator(strict_schema, registry=Registry()).is_valid(arguments)
    except Exception:
        raise SafetyError('Impossible de valider le schema MCP.') from None
    if not valid:
        raise SafetyError('Arguments incompatibles avec le schema MCP.')


def validate_tool_call(tool_name: str, arguments: dict[str, Any], discovered_tools: list[dict[str, Any]]) -> dict[str, Any]:
    tool = find_allowed_tool(tool_name, discovered_tools)
    server = tool['server']
    validate_arguments(arguments, tool.get('input_schema'))
    try:
        validated = MCPClient(server)._validate_tool(tool_name, arguments)
    except MCPClientError as error:
        raise SafetyError(str(error)) from None
    preview = is_preview(server, tool_name)
    return {'server': server, 'tool': tool_name, 'arguments': validated,
            'authorized': True, 'preview_only': preview,
            # La confirmation concerne l'exécution réelle ultérieure, pas la simulation.
            'requires_confirmation': preview}
