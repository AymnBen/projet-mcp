import json
import pytest
import os
from urllib.parse import urlparse, parse_qs
from urllib.request import urlopen
from mcp_minio.server import (
    list_buckets, list_objects, get_model_versions, 
    get_model_metadata, create_presigned_url, promote_model
)

def test_list_buckets_success():
    result = list_buckets()
    data = json.loads(result)
    assert isinstance(data, list)
    assert any(b["name"] == "models" for b in data)

def test_list_objects_success():
    result = list_objects("models", "v1/")
    data = json.loads(result)
    assert len(data) == 3
    assert any(obj["object_name"] == "v1/info.json" for obj in data)

def test_list_objects_invalid_bucket():
    result = list_objects("INVALID_BUCKET!")
    data = json.loads(result)
    assert "error" in data
    assert "invalide" in data["error"]

def test_get_model_versions():
    result = get_model_versions()
    data = json.loads(result)
    assert isinstance(data, list)
    assert "v1" in data

def test_get_model_metadata():
    result = get_model_metadata("v1")
    data = json.loads(result)
    assert "algo" in data
    assert "classification" in data

def test_create_presigned_url():

    result = create_presigned_url("v1", "info.json")
    data = json.loads(result)

    assert "presigned_url" in data

    url = urlparse(data["presigned_url"])

    assert url.netloc == os.getenv("MINIO_ENDPOINT")
    assert url.path == "/models/v1/info.json"

    params = parse_qs(url.query)

    assert "X-Amz-Signature" in params
    assert params["X-Amz-Expires"] == ["3600"]

    # Verifier que le lien fonctionne reellement
    with urlopen(data["presigned_url"], timeout=10) as response:
        assert response.status == 200

def test_promote_model_dry_run():
    result = promote_model("v1", "v2-test", dry_run=True)
    data = json.loads(result)
    assert data["dry_run"] is True
    assert len(data["results"]) == 3
    assert "[DRY-RUN]" in data["results"][0]