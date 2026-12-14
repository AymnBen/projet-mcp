"""Communication entre l'assistant IA et Ollama."""

from typing import Any

import httpx

from assistant.config import settings


class OllamaError(RuntimeError):
    """Erreur de communication avec Ollama."""


class OllamaClient:
    """Client HTTP permettant de communiquer avec Ollama."""

    def __init__(self):
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self.timeout = settings.ollama_timeout

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        """Envoie des messages et des outils au modele."""

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "temperature": settings.temperature,
                "num_ctx": settings.num_ctx,
                "num_predict": settings.num_predict
            }
        }

        # Ajout des outils uniquement s'ils sont fournis
        if tools is not None:
            payload["tools"] = tools

        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout
            )

            response.raise_for_status()

            result = response.json()

        except httpx.TimeoutException as error:
            raise OllamaError(
                "Delai de reponse Ollama depasse."
            ) from error

        except httpx.ConnectError as error:
            raise OllamaError(
                "Impossible de contacter Ollama. "
                "Verifiez que le service est demarre."
            ) from error

        except httpx.HTTPStatusError as error:
            raise OllamaError(
                f"Erreur HTTP Ollama : "
                f"{error.response.status_code}"
            ) from error

        except httpx.RequestError as error:
            raise OllamaError(
                "Erreur de communication avec Ollama."
            ) from error

        except ValueError as error:
            raise OllamaError(
                "Reponse JSON invalide."
            ) from error

        # Verification de la structure de la reponse
        if not isinstance(result, dict):
            raise OllamaError("Format de reponse invalide.")

        if not isinstance(result.get("message"), dict):
            raise OllamaError("Message Ollama manquant ou invalide.")

        if result.get("done") is not True:
            raise OllamaError("Reponse Ollama incomplete.")

        if result.get("done_reason") == "length":
            raise OllamaError("Limite de generation atteinte.")

        return result