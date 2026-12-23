"""Client for OpenAI-compatible /embeddings endpoints, such as Ollama's: text in, vectors out."""

import httpx

from understudy.models.base import ModelError

DEFAULT_TIMEOUT_SECONDS = 120.0
BATCH_SIZE = 32


class EmbeddingClient:
    """Turns texts into vectors, so texts that mean similar things get similar numbers."""

    def __init__(self, model_id: str, base_url: str, http_client: httpx.Client | None = None):
        self.model_id = model_id
        self.url = f"{base_url}/embeddings"
        self.http_client = http_client or httpx.Client(timeout=DEFAULT_TIMEOUT_SECONDS)

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector per text, in the same order, sent in batches."""
        vectors = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(self.embed_batch(texts[start : start + BATCH_SIZE]))
        return vectors

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """One request for up to BATCH_SIZE texts."""
        try:
            response = self.http_client.post(
                self.url, json={"model": self.model_id, "input": texts}
            )
            response.raise_for_status()
            rows = response.json()["data"]
        except httpx.HTTPError as error:
            raise ModelError(
                f"Embedding call to {self.url} failed: {error}. Is Ollama running, "
                f"and was the model pulled with: ollama pull {self.model_id}?"
            ) from error
        except (KeyError, ValueError) as error:
            raise ModelError(f"Embedding reply from {self.url} has no 'data' list.") from error
        rows.sort(key=lambda row: row["index"])
        return [row["embedding"] for row in rows]
