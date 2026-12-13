import json
from mcp.server.mcpserver import MCPServer
from mcp_minio.minio_client import create_minio_client
from mcp_minio.security import log_action, validate_bucket_name, validate_object_path

# Initialize MCP server
server = MCPServer("minio-mcp-server")

@server.tool()
def list_buckets() -> str:
    """
    List all accessible buckets in MinIO.
    Returns a JSON string.
    """
    try:
        client = create_minio_client(access_level="read")
        buckets = client.list_buckets()
        result = [{"name": b.name, "creation_date": str(b.creation_date)} for b in buckets]
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

if __name__ == "__main__":
    # Start server with stdio transport
    server.run(transport="stdio")

@server.tool()
def list_objects(bucket_name: str, prefix: str = "") -> str:
    """
    List objects in a specific MinIO bucket.
    Optionally filter by prefix (e.g., 'v1/').
    """
    try:
        client = create_minio_client(access_level="read")
        objects = client.list_objects(bucket_name, prefix=prefix, recursive=True)
        result = [{"object_name": obj.object_name, "size": obj.size, "last_modified": str(obj.last_modified)} for obj in objects]
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

@server.tool()
def get_model_versions(bucket_name: str = "models") -> str:
    """
    Get available model versions by looking for directories in the bucket.
    Assumes versions are top-level directories (e.g., 'v1/', 'v2/').
    """
    try:
        client = create_minio_client(access_level="read")
        # List objects with delimiter to get top-level "directories"
        objects = client.list_objects(bucket_name, recursive=False)
        versions = set()
        for obj in objects:
            if obj.is_dir:
                # Remove trailing slash
                versions.add(obj.object_name.rstrip('/'))
        return json.dumps(sorted(list(versions)), indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

@server.tool()
def get_model_metadata(version: str, bucket_name: str = "models") -> str:
    """
    Read the metadata file (info.json) for a specific model version.
    """
    try:
        client = create_minio_client(access_level="read")
        object_name = f"{version}/info.json"
        response = client.get_object(bucket_name, object_name)
        data = response.read().decode('utf-8')
        response.close()
        response.release_conn()
        # Return as parsed JSON
        return json.dumps(json.loads(data), indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

from datetime import timedelta

@server.tool()
def create_presigned_url(version: str, file_name: str, bucket_name: str = "models", expires_hours: int = 1) -> str:
    """
    Generate a presigned URL to download a specific model file.
    Default expiration is 1 hour.
    """
    try:
        client = create_minio_client(access_level="read")
        object_name = f"{version}/{file_name}"
        url = client.presigned_get_object(bucket_name, object_name, expires=timedelta(hours=expires_hours))
        return json.dumps({"presigned_url": url}, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

@server.tool()
def promote_model(source_version: str, target_version: str, dry_run: bool = True, bucket_name: str = "models") -> str:
    """
    Promote a model from a source version to a target version (e.g., staging to production).
    Preserves the source. Defaults to dry_run=True for safety.
    """
    try:
        client = create_minio_client(access_level="write")
        
        # Files to copy
        files_to_copy = ["classifier.joblib", "regressor.joblib", "info.json"]
        results = []
        
        for file_name in files_to_copy:
            source_obj = f"{source_version}/{file_name}"
            dest_obj = f"{target_version}/{file_name}"
            
            if dry_run:
                results.append(f"[DRY-RUN] Would copy {source_obj} to {dest_obj}")
            else:
                # MinIO copy operation
                from minio.commonconfig import CopySource
                client.copy_object(
                    bucket_name, 
                    dest_obj, 
                    CopySource(bucket_name, source_obj)
                )
                results.append(f"Copied {source_obj} to {dest_obj}")
                
        return json.dumps({"dry_run": dry_run, "results": results}, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})

    from mcp_minio.security import log_action, validate_bucket_name, validate_object_path

@server.tool()
def list_objects(bucket_name: str, prefix: str = "") -> str:
    """
    List objects in a specific MinIO bucket.
    Optionally filter by prefix (e.g., 'v1/').
    """
    try:
        # Validation des entrées
        validate_bucket_name(bucket_name)
        if prefix:
            validate_object_path(prefix)
            
        client = create_minio_client(access_level="read")
        objects = client.list_objects(bucket_name, prefix=prefix, recursive=True)
        result = [{"object_name": obj.object_name, "size": obj.size, "last_modified": str(obj.last_modified)} for obj in objects]
        
        log_action("list_objects", "SUCCESS", f"bucket={bucket_name}, prefix={prefix}")
        return json.dumps(result, indent=2)
    except Exception as e:
        log_action("list_objects", "FAILURE", str(e))
        return json.dumps({"error": str(e)})