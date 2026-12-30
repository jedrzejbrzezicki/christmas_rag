"""PDF -> text -> one chunk per section."""
from io import BytesIO

from pypdf import PdfReader

MAX_CHARS = 800  # keeps chunks within the embedding model's input limit


def extract_lines(data: bytes) -> list[tuple[int, str]]:
    pages = PdfReader(BytesIO(data)).pages
    lines = [(n, line.strip()) for n, page in enumerate(pages, 1)
             for line in (page.extract_text() or "").splitlines() if line.strip()]
    if not lines:
        raise ValueError("No extractable text (scanned or empty PDF)")
    return lines


def is_heading(line: str, previous: str) -> bool:
    return (len(line) <= 60 and line[0].isupper() and line[-1] not in ".,:;!?"
            and previous.endswith((".", "!", "?")))


def chunk(lines: list[tuple[int, str]]) -> list[dict]:
    """First line is the title, second is the first section heading."""
    title, rest = lines[0][1], lines[1:] or lines
    chunks, section, body, page, previous = [], rest[0][1], "", rest[0][0], ""

    def flush():
        if body:
            chunks.append({"content": f"{title} - {section}\n{body}",
                           "meta": {"title": title, "section": section, "page": page}})

    for number, line in rest[1:]:
        if is_heading(line, previous):
            flush()
            section, body, page = line, "", number
        else:
            if len(body) + len(line) > MAX_CHARS:
                flush()
                body, page = "", number
            body = f"{body} {line}".strip()
        previous = line
    flush()
    if not chunks:
        raise ValueError("Document produced no chunks")
    return chunks
