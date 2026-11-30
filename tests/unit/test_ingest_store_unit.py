from collections.abc import Sequence

import pytest
from sqlalchemy import create_engine

from ingest.chunk import Chunk
from ingest.store import EMBED_BATCH, embed_chunks, store_document
from tests.ingest_support import entry


def make_chunk(index: int) -> Chunk:
    return Chunk(index, f"x-s{index}", str(index), None, None, None, 1, 1, f"text {index}", 3)


def test_embeddings_are_requested_in_batches_and_keep_order() -> None:
    batches: list[int] = []

    def embed(texts: Sequence[str]) -> list[list[float]]:
        batches.append(len(texts))
        return [[float(t.split()[1])] for t in texts]

    chunks = [make_chunk(i) for i in range(EMBED_BATCH * 2 + 5)]
    vectors = embed_chunks(chunks, embed)
    assert batches == [EMBED_BATCH, EMBED_BATCH, 5]
    assert [v[0] for v in vectors] == [float(i) for i in range(len(chunks))]


def test_store_requires_one_vector_per_chunk() -> None:
    with pytest.raises(ValueError, match="one embedding per chunk"):
        store_document(create_engine("sqlite://"), entry(), [make_chunk(0)], [])
