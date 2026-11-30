import pytest

from core.embeddings import MODEL_DIR, get_embedder
from ingest.chunk import DEFAULT_LIMITS, Limits
from ingest.pipeline import process_pages
from tests.ingest_support import entry, fixture_pages

pytestmark = pytest.mark.skipif(not MODEL_DIR.is_dir(), reason="model not downloaded")


def test_count_tokens_includes_special_tokens() -> None:
    # fastembed's tokenizer is not a public API (the version is pinned); this pins its shape.
    assert get_embedder().count_tokens("hello world") == 4  # [CLS] hello world [SEP]


def test_count_tokens_is_capped_at_the_model_limit() -> None:
    assert get_embedder().count_tokens("tax " * 2000) == 512


def test_fixture_respects_the_cap_with_the_real_tokenizer() -> None:
    count = get_embedder().count_tokens
    limits = Limits(max_tokens=70, hard_cap=DEFAULT_LIMITS.hard_cap, min_tokens=20)
    result = process_pages(fixture_pages(), entry(), count, limits)
    assert len(result.chunks) > 12
    assert result.max_tokens <= 70
    assert all(count(chunk.content) == chunk.token_count for chunk in result.chunks)
    assert max(chunk.token_count for chunk in result.chunks) > 40  # the limit actually bit
