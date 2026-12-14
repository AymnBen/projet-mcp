import os
from typing import Literal

from dotenv import load_dotenv
from minio import Minio

load_dotenv()


def create_minio_client(
    access_level: Literal["read", "write"] = "read"
) -> Minio:
    """
    Crée un client MinIO avec des identifiants
    de lecture ou d'écriture.
    """

    if access_level not in ("read", "write"):
        raise ValueError("Niveau d'accès invalide.")

    endpoint = os.getenv("MINIO_ENDPOINT")

    access_key = os.getenv(
        f"MINIO_{access_level.upper()}_ACCESS_KEY"
    )

    secret_key = os.getenv(
        f"MINIO_{access_level.upper()}_SECRET_KEY"
    )

    missing = []

    if not endpoint:
        missing.append("MINIO_ENDPOINT")

    if not access_key:
        missing.append(f"MINIO_{access_level.upper()}_ACCESS_KEY")

    if not secret_key:
        missing.append(f"MINIO_{access_level.upper()}_SECRET_KEY")

    if missing:
        raise RuntimeError(
            "Variables d'environnement manquantes : "
            + ", ".join(missing)
        )

    secure = os.getenv(
        "MINIO_SECURE", "false"
    ).strip().lower() in ("true", "1", "yes", "on")

    return Minio(
        endpoint=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        secure=secure,
    )