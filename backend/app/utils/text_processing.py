"""Text extraction (PDF, DOCX, TXT, CSV), cleaning and chunking. All functions are blocking and are
called from worker threads, never directly inside the event loop."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".csv": "text/csv",
}


class ExtractionError(Exception):
    pass


def detect_type(filename: str, head: bytes) -> str:
    """Return the extension if the file name AND its content agree on a supported type."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_TYPES:
        raise ExtractionError(f"Unsupported file type '{ext or 'none'}'. Use PDF, DOCX, TXT or CSV.")
    if ext == ".pdf" and not head.startswith(b"%PDF-"):
        raise ExtractionError("File does not look like a PDF")
    if ext == ".docx" and not head.startswith(b"PK\x03\x04"):
        raise ExtractionError("File does not look like a DOCX document")
    if ext in (".txt", ".csv") and b"\x00" in head:
        raise ExtractionError("Text files must not contain binary data")
    return ext


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def extract_text(path: Path, ext: str) -> str:
    data = path.read_bytes()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ExtractionError("Encrypted PDFs are not supported")
            return "\n\n".join((page.extract_text() or "") for page in reader.pages)
        if ext == ".docx":
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            return "\n\n".join(parts)
        if ext == ".csv":
            reader = csv.reader(io.StringIO(_decode(data)))
            rows = list(reader)
            if not rows:
                return ""
            header, body = rows[0], rows[1:]
            # Each row becomes a self-contained "column: value" paragraph so it retrieves well.
            return "\n\n".join("; ".join(f"{h.strip()}: {v.strip()}" for h, v in zip(header, row, strict=False)
                                         if v.strip()) for row in body)
        return _decode(data)
    except ExtractionError:
        raise
    except Exception as exc:  # noqa: BLE001 - parser libraries raise many types
        raise ExtractionError(f"Could not read the file ({type(exc).__name__})") from exc


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"-\n(\w)", r"\1", text)  # re-join words hyphenated across lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


@dataclass
class Chunk:
    index: int
    content: str


def chunk_text(text: str, size: int = 1200, overlap: int = 200) -> list[Chunk]:
    """Greedy paragraph packing up to `size` characters, carrying `overlap` characters of context
    into the next chunk. Paragraphs longer than `size` are split on sentence boundaries."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    pieces: list[str] = []
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        if len(para) <= size:
            pieces.append(para)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", para)
        buf = ""
        for sentence in sentences:
            while len(sentence) > size:  # no sentence boundary at all: hard split
                pieces.append(sentence[:size])
                sentence = sentence[size - overlap:]
            if len(buf) + len(sentence) + 1 > size and buf:
                pieces.append(buf)
                buf = ""
            buf = f"{buf} {sentence}".strip()
        if buf:
            pieces.append(buf)

    chunks: list[Chunk] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > size:
            chunks.append(Chunk(len(chunks), current))
            tail = current[-overlap:]
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail
            current = f"{tail}\n\n{piece}" if len(tail) + len(piece) + 2 <= size else piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(Chunk(len(chunks), current))
    return chunks
