import numpy as np

from core.embeddings import QUERY_PREFIX, Embedder


class FakeModel:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[np.ndarray]:
        self.calls.append(texts)
        return [np.zeros(384, dtype=np.float32) for _ in texts]


def test_query_prefix_text_is_exact() -> None:
    assert QUERY_PREFIX == "Represent this sentence for searching relevant passages: "


def test_embed_query_adds_prefix() -> None:
    model = FakeModel()
    vector = Embedder(model).embed_query("can I deduct rent?")
    assert model.calls == [[QUERY_PREFIX + "can I deduct rent?"]]
    assert len(vector) == 384


def test_embed_documents_adds_no_prefix() -> None:
    model = FakeModel()
    vectors = Embedder(model).embed_documents(["a", "b"])
    assert model.calls == [["a", "b"]]
    assert len(vectors) == 2
