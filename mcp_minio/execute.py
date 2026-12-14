import argparse
import json
import sys

from uuid import uuid4
from minio.commonconfig import CopySource

from mcp_minio.minio_client import create_minio_client
from mcp_minio.security import (
    validate_version,
    log_action
)
from mcp_minio.server import promote_model
from mcp_kubernetes.approval import request_confirmation


FILES = [
    "classifier.joblib",
    "regressor.joblib",
    "info.json"
]


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("source")
    parser.add_argument("target")

    args = parser.parse_args()

    request_id = str(uuid4())
    action = "promote_model_execute"

    try:

        validate_version(args.source)
        validate_version(args.target)

        # 1. Simulation obligatoire

        preview = json.loads(
            promote_model(
                args.source,
                args.target,
                dry_run=True
            )
        )

        print(json.dumps(preview, indent=2))

        if preview.get("dry_run") is not True:
            raise ValueError("Simulation refusee")

        log_action(action, "PREVIEW_OK", request_id)

        # 2. Confirmation humaine obligatoire

        if not sys.stdin.isatty():
            log_action(action, "DENIED", request_id)
            return

        if not request_confirmation(
            "Promotion MinIO",
            {
                "source": args.source,
                "target": args.target
            }
        ):
            log_action(action, "DENIED", request_id)
            print("Promotion annulee.")
            return

        log_action(action, "APPROVED", request_id)

        # 3. Connexion avec les droits WRITE

        client = create_minio_client("write")

        # Verification de la destination

        existing = list(
            client.list_objects(
                "models",
                prefix=f"{args.target}/",
                recursive=True
            )
        )

        if existing:
            raise ValueError("Destination deja existante")

        # Verification des fichiers sources

        for file_name in FILES:
            client.stat_object(
                "models",
                f"{args.source}/{file_name}"
            )

        # 4. Copie reelle des fichiers

        for file_name in FILES:

            source = f"{args.source}/{file_name}"
            target = f"{args.target}/{file_name}"

            client.copy_object(
                "models",
                target,
                CopySource("models", source)
            )

            print(f"Copie : {source} -> {target}")

        # 5. Verification finale

        for file_name in FILES:

            client.stat_object(
                "models",
                f"{args.target}/{file_name}"
            )

        log_action(action, "EXECUTED", request_id)

        print("Promotion terminee avec succes.")

    except Exception:

        log_action(action, "FAILED", request_id)
        raise


if __name__ == "__main__":
    main()