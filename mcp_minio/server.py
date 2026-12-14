import json
import os
import secrets
import uvicorn

from minio import Minio
from starlette.responses import JSONResponse

from uuid import uuid4
from datetime import timedelta

from minio.error import S3Error

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from mcp_minio.minio_client import create_minio_client

from mcp_minio.security import (
    log_action,
    check_rate_limit,
    validate_bucket_name,
    validate_object_path,
    validate_version
)


server = MCPServer("MinIO MCP Server")


# ==========================================
# AUDIT ET SECURITE
# ==========================================

def audit_call(tool, function):

    request_id = str(uuid4())

    log_action(tool, "STARTED", request_id)

    try:

        check_rate_limit()

        result = function()

        log_action(tool, "SUCCESS", request_id)

        return json.dumps(
            result, indent=2, ensure_ascii=False
        )

    except ValueError as e:

        log_action(tool, "DENIED", request_id)

        return json.dumps({"error": str(e)})

    except S3Error as e:

        log_action(tool, "FAILURE", request_id)

        return json.dumps({"error": e.code})

    except Exception:

        log_action(tool, "FAILURE", request_id)

        return json.dumps({
            "error": "Erreur interne MinIO"
        })


# ==========================================
# 1. LISTER LES BUCKETS AUTORISES
# ==========================================

@server.tool(
    annotations=ToolAnnotations(read_only_hint=True)
)
def list_buckets() -> str:

    """Liste les buckets autorises."""

    def operation():

        client = create_minio_client("read")

        if client.bucket_exists("models"):
            return [{"name": "models"}]

        return []

    return audit_call("list_buckets", operation)


# ==========================================
# 2. LISTER LES OBJETS
# ==========================================

@server.tool(
    annotations=ToolAnnotations(read_only_hint=True)
)
def list_objects(
    bucket_name: str = "models",
    prefix: str = ""
) -> str:

    """Liste les fichiers des modeles."""

    def operation():

        validate_bucket_name(bucket_name)

        if prefix:
            validate_object_path(prefix)

        client = create_minio_client("read")

        objects = client.list_objects(
            bucket_name,
            prefix=prefix,
            recursive=True
        )

        return [
            {
                "object_name": obj.object_name,
                "size": obj.size,
                "last_modified": str(obj.last_modified)
            }
            for obj in objects
        ]

    return audit_call("list_objects", operation)


# ==========================================
# 3. LISTER LES VERSIONS
# ==========================================

@server.tool(
    annotations=ToolAnnotations(read_only_hint=True)
)
def get_model_versions(
    bucket_name: str = "models"
) -> str:

    """Liste les versions de modeles disponibles."""

    def operation():

        validate_bucket_name(bucket_name)

        client = create_minio_client("read")

        objects = client.list_objects(
            bucket_name,
            recursive=False
        )

        return sorted({
            obj.object_name.rstrip("/")
            for obj in objects
            if obj.is_dir
        })

    return audit_call(
        "get_model_versions", operation
    )


# ==========================================
# 4. METADONNEES DU MODELE
# ==========================================

@server.tool(
    annotations=ToolAnnotations(read_only_hint=True)
)
def get_model_metadata(
    version: str,
    bucket_name: str = "models"
) -> str:

    """Recupere les metadonnees info.json."""

    def operation():

        validate_bucket_name(bucket_name)
        validate_version(version)

        client = create_minio_client("read")

        object_name = f"{version}/info.json"

        response = client.get_object(
            bucket_name, object_name
        )

        try:
            return json.loads(
                response.read().decode("utf-8")
            )

        finally:
            response.close()
            response.release_conn()

    return audit_call(
        "get_model_metadata", operation
    )


# ==========================================
# 5. URL TEMPORAIRE DE TELECHARGEMENT
# ==========================================

@server.tool(
    annotations=ToolAnnotations(read_only_hint=True)
)
def create_presigned_url(
    version: str,
    file_name: str,
    bucket_name: str = "models",
    expires_hours: int = 1
) -> str:

    """Genere une URL temporaire de telechargement."""

    def operation():

        validate_bucket_name(bucket_name)
        validate_version(version)
        validate_object_path(file_name)

        if not 1 <= expires_hours <= 24:
            raise ValueError(
                "Expiration invalide : 1 a 24 heures"
            )

        client = create_minio_client("read")

        object_name = f"{version}/{file_name}"

        client.stat_object(
            bucket_name, object_name
        )

        public_endpoint = os.getenv(
            "MINIO_PUBLIC_ENDPOINT"
        )

        signer = client

        if public_endpoint:

            signer = Minio(
                public_endpoint,
                access_key=os.getenv(
                    "MINIO_READ_ACCESS_KEY"
                ),
                secret_key=os.getenv(
                    "MINIO_READ_SECRET_KEY"
                ),
                secure=False,
                region=os.getenv(
                    "MINIO_REGION", "us-east-1"
                )
            )

        url = signer.presigned_get_object(
            bucket_name,
            object_name,
            expires=timedelta(hours=expires_hours)
        )

        return {
            "presigned_url": url,
            "expires_hours": expires_hours
        }

    return audit_call(
        "create_presigned_url", operation
    )


# ==========================================
# 6. PROMOTION DU MODELE - DRY RUN
# ==========================================

@server.tool()
def promote_model(
    source_version: str,
    target_version: str,
    dry_run: bool = True,
    bucket_name: str = "models"
) -> str:

    """Simule la promotion d'une version de modele."""

    def operation():

        validate_bucket_name(bucket_name)

        validate_version(source_version)
        validate_version(target_version)

        if source_version == target_version:
            raise ValueError(
                "Source et destination identiques"
            )

        if not dry_run:
            raise ValueError(
                "Execution reelle interdite via MCP"
            )

        client = create_minio_client("read")

        files = [
            "classifier.joblib",
            "regressor.joblib",
            "info.json"
        ]

        results = []

        for file_name in files:

            source = (
                f"{source_version}/{file_name}"
            )

            destination = (
                f"{target_version}/{file_name}"
            )

            client.stat_object(
                bucket_name, source
            )

            try:
                client.stat_object(
                    bucket_name, destination
                )

            except S3Error as e:
                if e.code not in (
                    "NoSuchKey",
                    "NoSuchObject",
                    "NotFound"
                ):
                    raise

            else:
                raise ValueError(
                    "La destination existe deja"
                )

            results.append(
                f"[DRY-RUN] Would copy "
                f"{source} to {destination}"
            )

        return {
            "dry_run": True,
            "source_version": source_version,
            "target_version": target_version,
            "results": results
        }

    return audit_call("promote_model", operation)


# ==========================================
# DEMARRAGE DU SERVEUR
# ==========================================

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

    if transport == "streamable-http":

        token = os.getenv("MCP_AUTH_TOKEN")

        if not token:
            raise RuntimeError("MCP_AUTH_TOKEN manquant")

        app = server.streamable_http_app(
            host="127.0.0.1",
            json_response=True,
            stateless_http=True
        )

        protected_app = BearerAuthMiddleware(
            app, token
        )

        uvicorn.run(
            protected_app,
            host="127.0.0.1",
            port=8000
        )

    else:
        server.run(transport="stdio")