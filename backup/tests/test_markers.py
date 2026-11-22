import pytest

from p2s_coord.markers import END_MARKER, START_MARKER, upsert_marker


def test_upsert_marker_appends_one_block_and_is_idempotent() -> None:
    original = "# Project instructions\n"

    updated = upsert_marker(original, "Use the coordination service.\n")

    assert updated == (
        "# Project instructions\n\n"
        f"{START_MARKER}\nUse the coordination service.\n{END_MARKER}\n"
    )
    assert upsert_marker(updated, "Use the coordination service.\n") == updated


@pytest.mark.parametrize(
    "document",
    [
        f"{START_MARKER}\nincomplete\n",
        f"{END_MARKER}\n",
        f"{END_MARKER}\nbody\n{START_MARKER}\n",
        f"{START_MARKER}\none\n{END_MARKER}\n{START_MARKER}\ntwo\n{END_MARKER}\n",
    ],
)
def test_upsert_marker_rejects_malformed_or_duplicate_blocks(document: str) -> None:
    with pytest.raises(ValueError, match="malformed|duplicate"):
        upsert_marker(document, "replacement")


def test_upsert_marker_preserves_crlf_outside_block() -> None:
    document = "before\r\n" + START_MARKER + "\r\nold\r\n" + END_MARKER + "\r\nafter\r\n"

    updated = upsert_marker(document, "new")

    assert updated == "before\r\n" + START_MARKER + "\r\nnew\r\n" + END_MARKER + "\r\nafter\r\n"


def test_upsert_marker_rejects_inline_marker_occurrences() -> None:
    with pytest.raises(ValueError, match="malformed"):
        upsert_marker(f"prefix {START_MARKER}\n", "new")
