"""Extract plain text from uploaded documents (PDF, DOCX, and text-like files)."""
import io
import os

from .. import config

TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".yaml", ".yml",
    ".xml", ".html", ".htm", ".log", ".ini", ".cfg", ".toml", ".rtf",
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".h", ".cpp", ".hpp",
    ".cs", ".go", ".rs", ".rb", ".php", ".sh", ".bash", ".zsh", ".sql",
    ".css", ".scss", ".swift", ".kt", ".r", ".pl", ".lua", ".dart", ".ipynb",
}


def _truncate(text: str) -> str:
    limit = config.MAX_DOC_CHARS
    if len(text) > limit:
        return text[:limit] + "\n\n[... document truncated ...]"
    return text


def _looks_binary(data: bytes) -> bool:
    """Heuristic: NUL bytes in the first 8 KB mean this is not a text file."""
    return b"\x00" in data[:8192]


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            page_text = ""
        if page_text.strip():
            parts.append(f"--- Page {i} ---\n{page_text.strip()}")
    return "\n\n".join(parts).strip()


def _extract_docx(data: bytes) -> str:
    import docx

    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def extract_text(data: bytes, filename: str) -> str:
    """Return extracted text, or a note explaining why extraction failed."""
    ext = os.path.splitext(filename or "")[1].lower()
    try:
        if ext == ".pdf":
            text = _extract_pdf(data)
            if not text.strip():
                return "[This PDF has no extractable text (it may be a scanned image).]"
        elif ext == ".docx":
            text = _extract_docx(data)
        elif ext in TEXT_EXTENSIONS or not ext:
            text = _decode(data)
        elif _looks_binary(data):
            return f"[Unsupported binary file type '{ext}'; its contents were not read.]"
        else:
            # Unknown extension but looks like text: best-effort decode.
            text = _decode(data)
    except Exception as exc:  # noqa: BLE001
        return f"[Could not extract text from this file: {exc}]"

    text = text.strip()
    if not text:
        return "[No extractable text found in this file.]"
    return _truncate(text)
