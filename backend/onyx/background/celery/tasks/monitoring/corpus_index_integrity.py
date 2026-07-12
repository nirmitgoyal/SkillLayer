"""Pure decision logic for the corpus/index integrity guardrail.

Deliberately free of Celery/DB/index imports so it unit-tests without mocks.
The task in ``tasks.py`` wires the Postgres corpus count and the active-index
count into this function.
"""


def is_corpus_index_divergent(
    expected_chunks: int,
    actual_chunks: int,
    count_succeeded: bool,
    floor: int,
    low_ratio: float,
) -> bool:
    """Return True when the active index is missing a corpus Postgres claims.

    Strict, to stay high-signal:
      - a failed index count never alarms (transient OpenSearch errors),
      - tiny/empty tenants below ``floor`` never alarm (indexing-lag noise),
      - alarms only when the index holds essentially none of the expected
        chunks (``actual < expected * low_ratio``).
    """
    if not count_succeeded:
        return False
    if expected_chunks < floor:
        return False
    return actual_chunks < expected_chunks * low_ratio
