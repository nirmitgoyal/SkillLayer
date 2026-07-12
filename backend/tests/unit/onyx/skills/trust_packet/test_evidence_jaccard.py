from onyx.skills.trust_packet.evidence_jaccard import evidence_content_hashes
from onyx.skills.trust_packet.evidence_jaccard import is_material_drift
from onyx.skills.trust_packet.evidence_jaccard import jaccard_overlap


def _ref(content_hash: str) -> dict[str, str]:
    return {"content_hash": content_hash}


def test_content_hashes_dedupes() -> None:
    refs = [_ref("a"), _ref("a"), _ref("b")]
    assert evidence_content_hashes(refs) == {"a", "b"}


def test_jaccard_identical_sets_is_one() -> None:
    assert jaccard_overlap({"a", "b"}, {"a", "b"}) == 1.0


def test_jaccard_disjoint_sets_is_zero() -> None:
    assert jaccard_overlap({"a"}, {"b"}) == 0.0


def test_jaccard_partial_overlap() -> None:
    # intersection {b} = 1, union {a,b,c} = 3
    assert jaccard_overlap({"a", "b"}, {"b", "c"}) == 1 / 3


def test_jaccard_two_empty_sets_is_zero() -> None:
    assert jaccard_overlap(set(), set()) == 0.0


def test_material_drift_true_when_below_threshold_against_all() -> None:
    assert (
        is_material_drift(
            new_hashes={"x", "y"},
            published_hashes={"a", "b"},
            open_drift_hash_sets=[{"c"}, {"d"}],
            threshold=0.7,
        )
        is True
    )


def test_material_drift_false_when_similar_to_published() -> None:
    assert (
        is_material_drift(
            new_hashes={"a", "b", "c"},
            published_hashes={"a", "b", "c"},
            open_drift_hash_sets=[],
            threshold=0.7,
        )
        is False
    )


def test_material_drift_false_when_similar_to_an_open_drift() -> None:
    assert (
        is_material_drift(
            new_hashes={"a", "b", "c"},
            published_hashes={"z"},
            open_drift_hash_sets=[{"a", "b", "c"}],
            threshold=0.7,
        )
        is False
    )


def test_material_drift_false_when_new_evidence_empty() -> None:
    assert (
        is_material_drift(
            new_hashes=set(),
            published_hashes={"a"},
            open_drift_hash_sets=[],
            threshold=0.7,
        )
        is False
    )
