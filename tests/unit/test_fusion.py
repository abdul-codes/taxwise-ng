import pytest

from core.retrieval.fusion import fuse


def test_known_ranks() -> None:
    # 1: 1/61 + 1/62; 2: 1/62 + 1/61 (equal, so id breaks the tie); 3 and 4 trail.
    assert fuse([[1, 2, 3], [2, 1, 4]]) == [1, 2, 3, 4]


def test_agreement_beats_a_single_high_rank() -> None:
    # 9 and 7 lead one list each (tie, lower id first); 5 is second in both: 2/62 > 1/61.
    assert fuse([[9, 5], [7, 5]]) == [5, 7, 9]


def test_one_list_empty() -> None:
    assert fuse([[3, 1, 2], []]) == [3, 1, 2]
    assert fuse([[], [3, 1, 2]]) == [3, 1, 2]


def test_both_empty() -> None:
    assert fuse([[], []]) == []


def test_ties_go_to_lower_chunk_id() -> None:
    assert fuse([[8], [4]]) == [4, 8]


def test_keeps_eight() -> None:
    assert fuse([list(range(1, 21)), list(range(21, 41))]) == [1, 21, 2, 22, 3, 23, 4, 24]


def test_scores_use_k_of_60() -> None:
    # With k=60: 1/61 + 1/(60+3) beats 1/61 alone; with a tiny k the order would differ.
    assert fuse([[1, 2, 3], [2]], keep=3) == [2, 1, 3]


def test_weights_scale_each_ranking() -> None:
    # 1/61 for id 1 from the full-weight list beats 0.5/61 for id 2 from the half-weight list.
    assert fuse([[1], [2]], weights=[1.0, 0.5]) == [1, 2]
    assert fuse([[1], [2]], weights=[0.5, 1.0]) == [2, 1]


def test_weights_must_match_rankings() -> None:
    with pytest.raises(ValueError, match="one weight per ranking"):
        fuse([[1], [2]], weights=[1.0])
