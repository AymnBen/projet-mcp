"""Validation et securite des appels aux outils MCP."""

from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry

from assistant.mcp_client import (
    ALLOWED_READ_TOOLS,
    MCPClient,
    MCPClientError,
)


# ==========================================
# EXCEPTION DE SECURITE
# ==========================================

class SafetyError(RuntimeError):
    """Operation refusee par la couche de securite."""


# ==========================================
# FILTRAGE DES OUTILS AUTORISES
# ==========================================

def get_allowed_tools(
    discovered_tools: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Filtre les outils selon la liste blanche locale."""

    allowed_tools = []

    for tool in discovered_tools:

        if not isinstance(tool, dict):
            continue

        server = tool.get("server")
        name = tool.get("name")

        if not isinstance(server, str):
            continue

        if not isinstance(name, str):
            continue

        server_tools = ALLOWED_READ_TOOLS.get(
            server, {}
        )

        if (
            name in server_tools
            and tool.get("allowed") is True
        ):
            allowed_tools.append(tool)

    return allowed_tools


# ==========================================
# IDENTIFICATION D'UN OUTIL
# ==========================================

def find_allowed_tool(
    tool_name: str,
    discovered_tools: list[dict[str, Any]]
) -> dict[str, Any]:
    """Recherche un outil autorise et son serveur."""

    if not isinstance(tool_name, str):

        raise SafetyError(
            "Nom d'outil invalide."
        )

    allowed_tools = get_allowed_tools(
        discovered_tools
    )

    matches = [
        tool
        for tool in allowed_tools
        if tool["name"] == tool_name
    ]

    if not matches:

        raise SafetyError(
            "Outil inconnu ou non autorise."
        )

    if len(matches) != 1:

        raise SafetyError(
            "Identification de l'outil ambigue."
        )

    return matches[0]


# ==========================================
# VALIDATION JSON SCHEMA
# ==========================================

def validate_arguments(
    arguments: dict[str, Any],
    schema: dict[str, Any]
) -> None:
    """Verifie les arguments selon le schema MCP."""

    if not isinstance(arguments, dict):

        raise SafetyError(
            "Les arguments doivent etre un dictionnaire."
        )

    if not isinstance(schema, dict):

        raise SafetyError(
            "Schema MCP manquant ou invalide."
        )

    if schema.get("type") != "object":

        raise SafetyError(
            "Type de schema MCP non pris en charge."
        )

    strict_schema = deepcopy(schema)

    # Refuser les arguments non declares

    strict_schema["additionalProperties"] = False

    try:

        Draft202012Validator.check_schema(
            strict_schema
        )

        validator = Draft202012Validator(
            strict_schema,
            registry=Registry()
        )

        valid = validator.is_valid(arguments)

    except Exception:

        raise SafetyError(
            "Impossible de valider le schema MCP."
        ) from None

    if not valid:

        raise SafetyError(
            "Arguments incompatibles avec le schema MCP."
        )


# ==========================================
# VALIDATION COMPLETE D'UN APPEL
# ==========================================

def validate_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    discovered_tools: list[dict[str, Any]]
) -> dict[str, Any]:
    """Prepare un appel MCP autorise sans l'executer."""

    # 1. Identifier l'outil et son serveur

    tool = find_allowed_tool(
        tool_name,
        discovered_tools
    )

    server = tool["server"]

    # 2. Verifier le schema des arguments

    validate_arguments(
        arguments,
        tool.get("input_schema")
    )

    # 3. Appliquer les restrictions metier
    # deja implementees dans le client MCP

    client = MCPClient(server)

    try:

        validated_arguments = (
            client._validate_read_tool(
                tool_name,
                arguments
            )
        )

    except MCPClientError as error:

        raise SafetyError(
            str(error)
        ) from None

    # 4. Retourner l'appel valide

    return {
        "server": server,
        "tool": tool_name,
        "arguments": validated_arguments,
        "authorized": True,
        "requires_confirmation": False
    }