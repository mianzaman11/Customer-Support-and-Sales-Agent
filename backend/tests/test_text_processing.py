import pytest

from app.utils.text_processing import ExtractionError, chunk_text, clean_text, detect_type, extract_text
from tests.files import make_docx, make_pdf


def test_detect_type_checks_extension_and_content():
    assert detect_type("a.pdf", b"%PDF-1.4 ...") == ".pdf"
    with pytest.raises(ExtractionError):
        detect_type("a.pdf", b"not a pdf")
    with pytest.raises(ExtractionError):
        detect_type("a.exe", b"MZ")
    with pytest.raises(ExtractionError):
        detect_type("a.txt", b"bin\x00ary")


def test_extract_pdf_docx_csv(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(make_pdf("Our return window is 30 days"))
    assert "return window is 30 days" in extract_text(pdf, ".pdf")
    docx = tmp_path / "a.docx"
    docx.write_bytes(make_docx(["Shipping takes 3 days.", "We ship worldwide."]))
    assert "We ship worldwide." in extract_text(docx, ".docx")
    csv = tmp_path / "a.csv"
    csv.write_text("product,price\nWidget,10 USD\nGadget,25 USD\n")
    text = extract_text(csv, ".csv")
    assert "product: Widget; price: 10 USD" in text


def test_clean_text():
    assert clean_text("Hello\x00  world\r\n\r\n\r\n\r\nNext  line") == "Hello world\n\nNext line"
    assert clean_text("inter-\nnational") == "international"


def test_chunking_respects_size_and_overlap():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 40 for i in range(20))
    chunks = chunk_text(text, size=500, overlap=100)
    assert len(chunks) > 3
    assert all(len(c.content) <= 500 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    # Overlap: the end of one chunk reappears at the start of the next.
    assert chunks[0].content[-30:].split()[-1] in chunks[1].content[:150]


def test_long_paragraph_without_punctuation_is_split():
    chunks = chunk_text("x" * 3000, size=1000, overlap=100)
    assert all(len(c.content) <= 1000 for c in chunks)
    assert len(chunks) >= 3
