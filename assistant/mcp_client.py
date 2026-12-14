"""Client MCP pour les serveurs Kubernetes et MinIO."""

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


# ==========================================
# CONFIGURATION
# ==========================================

load_dotenv(BASE_DIR / ".env")


class MCPClientError(RuntimeError):
    """Erreur de communication ou de securite MCP."""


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

    "kubernetes_read": {
        "list_pods": {"namespace"},
        "describe_deployment": {"name", "namespace"},
    },

    "minio": {
        "list_buckets": set(),
        "list_objects": {"bucket_name", "prefix"},
        "get_model_versions": {"bucket_name"},
        "get_model_metadata": {"version", "bucket_name"},
    },
}


# Type de resultat attendu pour chaque outil

EXPECTED_RESULT_TYPES = {
    "list_pods": list,
    "describe_deployment": dict,
    "list_buckets": list,
    "list_objects": list,
    "get_model_versions": list,
    "get_model_metadata": dict,
}


# ==========================================
# NORMALISATION DES RESULTATS MCP
# ==========================================

def decode_json(value: Any) -> Any:
    """Decode une chaine JSON lorsque cela est necessaire."""

    if not isinstance(value, str):
        return value

    try:
        return json.loads(value)

    except json.JSONDecodeError:
        raise MCPClientError(
            "Le serveur a retourne un contenu JSON invalide."
        ) from None


def normalize_result(
    result: Any,
    tool_name: str
) -> Any:
    """Transforme une reponse MCP en donnees Python."""

    # Erreur signalee directement par MCP

    if result.is_error:
        raise MCPClientError(
            f"Erreur MCP pour l'outil {tool_name}."
        )

    # Priorite aux donnees structurees

    structured = result.structured_content

    if structured is not None:

        data = structured

        # Certains outils encapsulent leur resultat
        # dans une propriete "result".

        if (
            isinstance(data, dict)
            and set(data) == {"result"}
        ):
            data = data["result"]

        data = decode_json(data)

    else:

        # Recuperation du contenu textuel

        values = []

        for block in result.content:

            if getattr(block, "type", None) == "text":

                values.append(
                    decode_json(block.text)
                )

        if not values:

            raise MCPClientError(
                "Aucun resultat exploitable retourne."
            )

        if len(values) == 1:
            data = values[0]

        else:
            data = values

        # Compatibilite avec un seul pod
        # retourne sous forme de bloc texte.

        if (
            tool_name == "list_pods"
            and isinstance(data, dict)
            and "error" not in data
        ):
            data = [data]

    # Detection des erreurs metier

    if isinstance(data, dict) and "error" in data:

        raise MCPClientError(
            f"Erreur metier retournee par {tool_name}."
        )

    if isinstance(data, list):

        for item in data:

            if isinstance(item, dict) and "error" in item:

                raise MCPClientError(
                    f"Erreur metier retournee par {tool_name}."
                )

    # Verification du type de resultat

    expected_type = EXPECTED_RESULT_TYPES.get(tool_name)

    if expected_type is not None:

        if not isinstance(data, expected_type):

            raise MCPClientError(
                f"Format de resultat inattendu "
                f"pour {tool_name}."
            )

    return data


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
    # CONNEXION AUTHENTIFIEE
    # ======================================

    @asynccontextmanager
    async def _connection(self):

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
    # DECOUVERTE DES OUTILS
    # ======================================

    async def list_tools(self) -> list[dict[str, Any]]:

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
                            "input_schema": tool.input_schema,
                            "allowed": tool.name in
                            ALLOWED_READ_TOOLS.get(
                                self.server_name, {}
                            )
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
    # VALIDATION DES ARGUMENTS
    # ======================================

    def _validate_read_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any]
    ) -> dict[str, Any]:

        server_tools = ALLOWED_READ_TOOLS.get(
            self.server_name
        )

        if server_tools is None:

            raise MCPClientError(
                "Execution interdite sur ce serveur."
            )

        if (
            not isinstance(tool_name, str)
            or tool_name not in server_tools
        ):

            raise MCPClientError(
                "Outil non autorise."
            )

        if not isinstance(arguments, dict):

            raise MCPClientError(
                "Les arguments doivent etre un dictionnaire."
            )

        validated = arguments.copy()

        if set(validated) - server_tools[tool_name]:

            raise MCPClientError(
                "Argument non autorise."
            )

        # ==================================
        # VALIDATION KUBERNETES
        # ==================================

        if self.server_name == "kubernetes_read":

            namespace = validated.get(
                "namespace",
                "default"
            )

            if namespace != "default":

                raise MCPClientError(
                    "Namespace non autorise."
                )

            validated["namespace"] = namespace

            if tool_name == "describe_deployment":

                name = validated.get("name")

                if (
                    not isinstance(name, str)
                    or not name.strip()
                ):

                    raise MCPClientError(
                        "Le nom du Deployment est obligatoire."
                    )

        # ==================================
        # VALIDATION MINIO
        # ==================================

        elif self.server_name == "minio":

            if tool_name != "list_buckets":

                bucket = validated.get(
                    "bucket_name",
                    "models"
                )

                if bucket != "models":

                    raise MCPClientError(
                        "Bucket non autorise."
                    )

                validated["bucket_name"] = bucket

            if tool_name == "list_objects":

                prefix = validated.get("prefix", "")

                if not isinstance(prefix, str):

                    raise MCPClientError(
                        "Prefixe invalide."
                    )

                if (
                    ".." in prefix
                    or prefix.startswith("/")
                    or "\\" in prefix
                    or any(ord(c) < 32 for c in prefix)
                ):

                    raise MCPClientError(
                        "Chemin d'objet non autorise."
                    )

                validated["prefix"] = prefix

            if tool_name == "get_model_metadata":

                version = validated.get("version")

                if (
                    not isinstance(version, str)
                    or not re.fullmatch(
                        r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}",
                        version
                    )
                    or ".." in version
                ):

                    raise MCPClientError(
                        "Version du modele invalide."
                    )

        return validated

    # ======================================
    # EXECUTION SECURISEE
    # ======================================

    async def call_read_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any]
    ) -> dict[str, Any]:

        validated = self._validate_read_tool(
            tool_name,
            arguments
        )

        try:

            async with self._connection() as client:

                result = await client.call_tool(
                    tool_name,
                    validated
                )

        except MCPClientError:

            raise

        except Exception as error:

            raise MCPClientError(
                f"Echec de l'appel MCP sur "
                f"{self.server_name} "
                f"({type(error).__name__})."
            ) from None

        # Normalisation et verification du resultat

        data = normalize_result(
            result,
            tool_name
        )

        return {
            "server": self.server_name,
            "tool": tool_name,
            "arguments": validated,
            "success": True,
            "data": data
        }


# ==========================================
# DECOUVERTE CENTRALISEE
# ==========================================

async def discover_all_tools(
    allowed_only: bool = False
) -> list[dict[str, Any]]:
    """Recupere les outils des trois serveurs MCP."""

    all_tools = []

    for server_name in SERVERS:

        client = MCPClient(server_name)

        tools = await client.list_tools()

        if allowed_only:

            tools = [
                tool
                for tool in tools
                if tool["allowed"]
            ]

        all_tools.extend(tools)

    return all_tools