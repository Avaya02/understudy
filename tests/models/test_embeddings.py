import json

import httpx
import pytest

from understudy.models.base import ModelError
from understudy.models.embeddings import BATCH_SIZE, EmbeddingClient


def fake_server(requests: list[dict]) -> httpx.Client:
    """Answers each text with [its length, 1.0], listed out of order like some servers do."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        rows = [
            {"index": index, "embedding": [float(len(text)), 1.0]}
            for index, text in enumerate(body["input"])
        ]
        return httpx.Response(200, json={"data": list(reversed(rows))})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_returns_one_vector_per_text_in_order() -> None:
    client = EmbeddingClient("embed-test", "http://local/v1", fake_server([]))
    assert client.embed(["a", "bbb"]) == [[1.0, 1.0], [3.0, 1.0]]


def test_sends_the_model_and_splits_into_batches() -> None:
    requests: list[dict] = []
    client = EmbeddingClient("embed-test", "http://local/v1", fake_server(requests))
    vectors = client.embed(["x"] * (BATCH_SIZE + 1))
    assert len(vectors) == BATCH_SIZE + 1
    assert [len(request["input"]) for request in requests] == [BATCH_SIZE, 1]
    assert requests[0]["model"] == "embed-test"


def test_server_error_says_how_to_fix_it() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(404, json={}))
    client = EmbeddingClient("embed-test", "http://local/v1", httpx.Client(transport=transport))
    with pytest.raises(ModelError, match="ollama pull embed-test"):
        client.embed(["a"])


def test_reply_without_data_is_an_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"oops": []}))
    client = EmbeddingClient("embed-test", "http://local/v1", httpx.Client(transport=transport))
    with pytest.raises(ModelError, match="no 'data'"):
        client.embed(["a"])
