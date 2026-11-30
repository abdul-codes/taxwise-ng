"""Embedding model access. Lazy, thread-safe, one instance per process.

QUERY_PREFIX lives only here: fastembed's own query_embed() adds no prefix, so every
search query must go through Embedder.embed_query().
"""

import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MODEL_NAME = "BAAI/bge-small-en-v1.5"
# Populated by scripts/fetch_model.sh; resolved from this file so it also works in /var/task.
MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "bge-small-en-v1.5"


class Embedder:
    def __init__(self, model: Any) -> None:
        self._model = model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._run(list(texts))

    def embed_query(self, text: str) -> list[float]:
        return self._run([QUERY_PREFIX + text])[0]

    def count_tokens(self, text: str) -> int:
        """Length the model sees, special tokens included. Capped at 512, its truncation limit."""
        return len(self._model.model.tokenizer.encode(text).ids)

    def _run(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(texts)]


def _load_model() -> Any:
    # Imported here so /health and /calculate never pay for onnxruntime.
    from fastembed import TextEmbedding

    if not MODEL_DIR.is_dir():
        raise FileNotFoundError(f"{MODEL_DIR} missing; run scripts/fetch_model.sh")
    return TextEmbedding(
        model_name=MODEL_NAME,
        specific_model_path=str(MODEL_DIR),
        local_files_only=True,
    )


_lock = threading.Lock()
_embedder: Embedder | None = None


def is_loaded() -> bool:
    return _embedder is not None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        with _lock:
            if _embedder is None:
                _embedder = Embedder(_load_model())
    return _embedder
