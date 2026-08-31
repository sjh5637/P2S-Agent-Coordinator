"""Managed HTML marker blocks for root instruction documents."""

START_MARKER = "<!-- P2S-COORD:START -->"
END_MARKER = "<!-- P2S-COORD:END -->"
P2S_START_MARKER = START_MARKER
P2S_END_MARKER = END_MARKER


def upsert_marker(document: str, content: str) -> str:
    """Replace the single managed block, or append it when absent."""
    starts = document.count(START_MARKER)
    ends = document.count(END_MARKER)
    if starts != ends:
        raise ValueError("malformed P2S marker block")
    if starts > 1:
        raise ValueError("duplicate P2S marker blocks")
    if starts and document.index(END_MARKER) < document.index(START_MARKER):
        raise ValueError("malformed P2S marker block")

    body = content.strip("\n")
    block = f"{START_MARKER}\n{body}\n{END_MARKER}\n"
    if starts == 0:
        if not document:
            return block
        return document.rstrip("\n") + "\n\n" + block

    start = document.index(START_MARKER)
    end = document.index(END_MARKER, start) + len(END_MARKER)
    before = document[:start]
    after = document[end:].lstrip("\n")
    return before.rstrip("\n") + ("\n\n" if before.strip() else "") + block + after
