"""Client MCP pour les serveurs Kubernetes et MinIO."""

import os
from contextlib import asynccontextmanager
from typing import Any

import httpx2

from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from assistant.config import BASE_DIR


# ==========================================
# CHARGEMENT DE LA CONFIGURATION
# ==========================================

load_dotenv(BASE_DIR / ".env")


# ==========================================
# GESTION DES ERREURS
# ==========================================

class MCPClientError(RuntimeError):
    """Erreur de communication ou de securite MCP."""


# ==========================================
# CONFIGURATION DES SERVEURS MCP
# ==========================================

SERVERS = {
    "kubernetes_read": {
        "url": "http://127.0.0.1:8001/mcp",
        "token_env": "MCP_READ_KEY",
    },

    "kubernetes_write": {
        "url": "http://127.0.0.1:8002/mcp",
        "token_env": "MCP_WRITE_KEY",
    },

    "minio": {
        "url": "http://127.0.0.1:8003/mcp",
        "token_env": "MCP_MINIO_KEY",
    },
}


# ==========================================
# OUTILS DE LECTURE AUTORISES
# ==========================================

ALLOWED_READ_TOOLS = {
    "list_pods": {"namespace"},
    "describe_deployment": {"name", "namespace"},
}


# ==========================================
# CLIENT MCP
# ==========================================

class MCPClient:
    """Client de communication avec les serveurs MCP."""

    def __init__(self, server_name: str):

        if server_name not in SERVERS:
            raise MCPClientError(
                f"Serveur MCP inconnu : {server_name}"
            )

        self.server_name = server_name

        config = SERVERS[server_name]

        self.url = config["url"]
        self.token_env = config["token_env"]

    # ======================================
    # CONNEXION AU SERVEUR MCP
    # ======================================

    @asynccontextmanager
    async def _connection(self):
        """Etablit une connexion MCP authentifiee."""

        token = os.getenv(self.token_env)

        if not token or not token.strip():
            raise MCPClientError(
                f"Variable manquante : {self.token_env}"
            )

        headers = {
            "Authorization": f"Bearer {token}"
        }

        async with httpx2.AsyncClient(
            headers=headers,
            timeout=httpx2.Timeout(
                30.0,
                read=60.0
            ),
            trust_env=False,
            follow_redirects=False
        ) as http_client:

            transport = streamable_http_client(
                self.url,
                http_client=http_client
            )

            async with Client(transport) as client:
                yield client

    # ======================================
    # DECOUVERTE DYNAMIQUE DES OUTILS
    # ======================================

    async def list_tools(self) -> list[dict[str, Any]]:
        """Recupere les outils disponibles sur le serveur."""

        tools = []
        cursor = None
        seen_cursors = set()

        try:

            async with self._connection() as client:

                while True:

                    if cursor is None:
                        result = await client.list_tools()
                    else:
                        result = await client.list_tools(
                            cursor=cursor
                        )

                    for tool in result.tools:

                        tools.append({
                            "server": self.server_name,
                            "name": tool.name,
                            "description": tool.description or "",
                            "input_schema": tool.input_schema
                        })

                    cursor = result.next_cursor

                    if cursor is None:
                        break

                    if cursor in seen_cursors:
                        raise MCPClientError(
                            "Pagination MCP invalide."
                        )

                    seen_cursors.add(cursor)

            return tools

        except MCPClientError:
            raise

        except Exception as error:

            raise MCPClientError(
                f"Connexion ou decouverte impossible "
                f"sur {self.server_name} "
                f"({type(error).__name__})."
            ) from None

    # ======================================
    # VALIDATION DES OUTILS DE LECTURE
    # ======================================

    def _validate_read_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Verifie l'outil et ses arguments avant execution."""

        # Autoriser uniquement Kubernetes READ

        if self.server_name != "kubernetes_read":

            raise MCPClientError(
                "Execution autorisee uniquement "
                "sur Kubernetes READ."
            )

        # Verifier le nom de l'outil

        if (
            not isinstance(tool_name, str)
            or tool_name not in ALLOWED_READ_TOOLS
        ):

            raise MCPClientError(
                "Outil non autorise."
            )

        # Verifier le format des arguments

        if not isinstance(arguments, dict):

            raise MCPClientError(
                "Les arguments doivent etre "
                "un dictionnaire."
            )

        # Copier les arguments pour ne pas modifier
        # le dictionnaire fourni par l'appelant

        validated_arguments = arguments.copy()

        # Refuser les arguments inconnus

        if (
            set(validated_arguments)
            - ALLOWED_READ_TOOLS[tool_name]
        ):

            raise MCPClientError(
                "Argument non autorise."
            )

        # Limiter les operations au namespace default

        namespace = validated_arguments.get(
            "namespace",
            "default"
        )

        if (
            not isinstance(namespace, str)
            or namespace != "default"
        ):

            raise MCPClientError(
                "Namespace non autorise."
            )

        validated_arguments["namespace"] = namespace

        # Verifier le nom du Deployment

        if tool_name == "describe_deployment":

            name = validated_arguments.get("name")

            if not isinstance(name, str) or not name.strip():

                raise MCPClientError(
                    "Le nom du Deployment est obligatoire."
                )

        return validated_arguments

    # ======================================
    # EXECUTION SECURISEE DES OUTILS READ
    # ======================================

    async def call_read_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Execute un outil de lecture Kubernetes autorise."""

        # Validation avant toute connexion au serveur

        validated_arguments = self._validate_read_tool(
            tool_name,
            arguments
        )

        try:

            async with self._connection() as client:

                result = await client.call_tool(
                    tool_name,
                    validated_arguments
                )

        except MCPClientError:
            raise

        except Exception as error:

            raise MCPClientError(
                f"Echec de l'appel MCP sur "
                f"{self.server_name} "
                f"({type(error).__name__})."
            ) from None

        # Verifier si le serveur signale une erreur

        if result.is_error:

            raise MCPClientError(
                f"Le serveur a signale une erreur "
                f"pour {tool_name}."
            )

        # Retourner le resultat dans un format exploitable

        return {
            "server": self.server_name,
            "tool": tool_name,
            "arguments": validated_arguments,
            "success": True,

            "structured_content": (
                result.structured_content
            ),

            "content": [
                block.model_dump(mode="json")
                for block in result.content
            ]
        }