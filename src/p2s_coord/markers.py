"""Managed HTML marker blocks for root instruction documents."""

START_MARKER = "<!-- P2S-COORD:START -->"
END_MARKER = "<!-- P2S-COORD:END -->"
P2S_START_MARKER = START_MARKER
P2S_END_MARKER = END_MARKER


def upsert_marker(document: str, content: str) -> str:
    """Replace the single managed block, or append it when absent."""
    lines = document.splitlines(keepends=True)
    marker_lines = [line.rstrip("\r\n") for line in lines]
    starts = marker_lines.count(START_MARKER)
    ends = marker_lines.count(END_MARKER)
    if (START_MARKER in document and starts != document.count(START_MARKER)) or (
        END_MARKER in document and ends != document.count(END_MARKER)
    ):
        raise ValueError("malformed P2S marker block")
    if starts != ends:
        raise ValueError("malformed P2S marker block")
    if starts > 1:
        raise ValueError("duplicate P2S marker blocks")
    start_line = marker_lines.index(START_MARKER) if starts else -1
    end_line = marker_lines.index(END_MARKER) if ends else -1
    if starts and end_line < start_line:
        raise ValueError("malformed P2S marker block")

    newline = "\r\n" if "\r\n" in document else "\n"
    body = newline.join(content.strip("\r\n").replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    if starts == 0:
        block = f"{START_MARKER}{newline}{body}{newline}{END_MARKER}{newline}"
        if not document:
            return block
        return document + ("" if document.endswith(("\n", "\r")) else newline) + newline + block

    start = sum(len(line) for line in lines[:start_line])
    end = sum(len(line) for line in lines[: end_line + 1])
    end_suffix = lines[end_line][len(END_MARKER) :]
    block = f"{START_MARKER}{newline}{body}{newline}{END_MARKER}{end_suffix}"
    return document[:start] + block + document[end:]


def remove_marker(document: str) -> str:
    """Remove exactly one managed marker block while preserving other content."""
    lines = document.splitlines(keepends=True)
    marker_lines = [line.rstrip("\r\n") for line in lines]
    starts = marker_lines.count(START_MARKER)
    ends = marker_lines.count(END_MARKER)
    if (START_MARKER in document and starts != document.count(START_MARKER)) or (
        END_MARKER in document and ends != document.count(END_MARKER)
    ):
        raise ValueError("malformed P2S marker block")
    if starts != ends or starts > 1:
        raise ValueError("duplicate or malformed P2S marker block")
    if starts == 0:
        return document
    start_line = marker_lines.index(START_MARKER)
    end_line = marker_lines.index(END_MARKER)
    if end_line < start_line:
        raise ValueError("malformed P2S marker block")

    start = sum(len(line) for line in lines[:start_line])
    end = sum(len(line) for line in lines[: end_line + 1])
    newline = "\r\n" if "\r\n" in document else "\n"
    prefix = document[:start].rstrip("\r\n")
    suffix = document[end:].lstrip("\r\n")
    if prefix and suffix:
        return prefix + newline + suffix
    if prefix:
        return prefix + newline
    return suffix
