"""Configuration centrale de l'assistant IA."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# Racine du projet
BASE_DIR = Path(__file__).resolve().parent.parent

# Chargement des variables d'environnement
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Parametres de configuration de l'assistant."""

    ollama_base_url: str = os.getenv(
        "OLLAMA_BASE_URL",
        "http://localhost:11434"
    )

    ollama_model: str = os.getenv(
        "OLLAMA_MODEL",
        "qwen3:1.7b"
    )

    ollama_timeout: int = int(
        os.getenv("OLLAMA_TIMEOUT", "180")
    )

    temperature: float = float(
        os.getenv("OLLAMA_TEMPERATURE", "0.1")
    )

    num_ctx: int = int(
        os.getenv("OLLAMA_NUM_CTX", "2048")
    )

    num_predict: int = int(
        os.getenv("OLLAMA_NUM_PREDICT", "256")
    )


settings = Settings()