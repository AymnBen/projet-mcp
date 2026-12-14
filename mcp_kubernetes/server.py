from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
import os
import secrets
import uvicorn

from starlette.responses import JSONResponse

if __package__:
    from . import k8s_client
    from .audit import audit_call
else:
    import k8s_client
    from audit import audit_call


mcp = MCPServer("Kubernetes MCP Server")


# ==========================================
# OUTILS DE LECTURE
# ==========================================

@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def list_pods(namespace: str = "default") -> list[dict]:
    """Liste les pods Kubernetes."""

    return audit_call(
        "list_pods",
        k8s_client.list_pods,
        namespace=namespace
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def describe_deployment(
    name: str,
    namespace: str = "default"
) -> dict:
    """Decrit un Deployment Kubernetes."""

    return audit_call(
        "describe_deployment",
        k8s_client.describe_deployment,
        name=name,
        namespace=namespace
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_logs(
    pod_name: str,
    namespace: str = "default",
    tail_lines: int = 50,
    container: str | None = None
) -> str:
    """Consulte les logs d'un pod."""

    return audit_call(
        "get_logs",
        k8s_client.get_logs,
        pod_name=pod_name,
        namespace=namespace,
        tail_lines=tail_lines,
        container=container
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_events(namespace: str = "default") -> list[dict]:
    """Consulte les evenements Kubernetes."""

    return audit_call(
        "get_events",
        k8s_client.get_events,
        namespace=namespace
    )


# ==========================================
# OUTILS D'ECRITURE - SIMULATION
# ==========================================

@mcp.tool()
def scale_deployment(
    name: str,
    replicas: int,
    namespace: str = "default"
) -> dict:
    """Simule la modification du nombre de replicas."""

    return audit_call(
        "scale_deployment",
        k8s_client.scale_deployment,
        name=name,
        replicas=replicas,
        namespace=namespace
    )


@mcp.tool()
def restart_rollout(
    name: str,
    namespace: str = "default"
) -> dict:
    """Simule le redemarrage d'un Deployment."""

    return audit_call(
        "restart_rollout",
        k8s_client.restart_rollout,
        name=name,
        namespace=namespace
    )


@mcp.tool()
def rollback(
    name: str,
    revision: int,
    namespace: str = "default"
) -> dict:
    """Simule un rollback."""

    return audit_call(
        "rollback",
        k8s_client.rollback,
        name=name,
        revision=revision,
        namespace=namespace
    )

class BearerAuthMiddleware:

    def __init__(self, app, token):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])

        authorization = headers.get(
            b"authorization", b""
        )

        expected = f"Bearer {self.token}".encode()

        if not secrets.compare_digest(
            authorization, expected
        ):
            response = JSONResponse(
                {"error": "Unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"}
            )

            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)

if __name__ == "__main__":

    transport = os.getenv("MCP_TRANSPORT", "stdio")
    role = os.getenv("MCP_K8S_ROLE", "local")

    if role == "read":
        for tool in [
            "scale_deployment",
            "restart_rollout",
            "rollback"
        ]:
            mcp.remove_tool(tool)

    elif role == "write":
        for tool in [
            "list_pods",
            "describe_deployment",
            "get_logs",
            "get_events"
        ]:
            mcp.remove_tool(tool)

    elif transport != "stdio":
        raise RuntimeError("Role MCP invalide")

    if transport == "streamable-http":

        token = os.getenv("MCP_AUTH_TOKEN")

        if not token:
            raise RuntimeError("MCP_AUTH_TOKEN manquant")

        app = mcp.streamable_http_app(
            host="127.0.0.1",
            json_response=True,
            stateless_http=True
        )

        protected_app = BearerAuthMiddleware(app, token)

        uvicorn.run(
            protected_app,
            host="127.0.0.1",
            port=8000
        )

    else:
        mcp.run(transport="stdio")