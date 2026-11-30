"""Weighted reciprocal rank fusion of ranked chunk-id lists."""

from collections.abc import Sequence

RRF_K = 60
KEEP = 8


def fuse(
    rankings: Sequence[Sequence[int]],
    k: int = RRF_K,
    keep: int = KEEP,
    weights: Sequence[float] | None = None,
) -> list[int]:
    """Best `keep` ids by sum of weight / (k + rank), rank starting at 1; ties go to the lower id.

    Weights default to 1 for every ranking.
    """
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings):
        raise ValueError("fuse: one weight per ranking")
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k + rank)
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return ordered[:keep]
