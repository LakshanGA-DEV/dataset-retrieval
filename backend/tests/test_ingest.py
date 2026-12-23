import io
import zipfile

import pytest
from docx import Document
from pypdf import PdfWriter

from datafindr.ingest import IngestError, extract


def pdf(text: str | None, password: str | None = None) -> bytes:
    """A minimal one-page PDF, so the test needs no PDF-writing dependency."""
    stream = b""
    if text:
        lines = " ".join(f"({line}) Tj 0 -20 Td" for line in text.split("\n"))
        stream = f"BT /F1 14 Tf 60 700 Td {lines} ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start
    if not password:
        return bytes(out)
    writer = PdfWriter(clone_from=io.BytesIO(bytes(out)))
    writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def docx(*paragraphs) -> bytes:
    document = Document()
    for style, text in paragraphs:
        document.add_paragraph(text, style=style)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_pdf():
    result = extract(
        "paper.pdf", pdf("Predicting Crop Yield From Rainfall Records\nAbstract\n" + "We study farms. " * 8)
    )
    assert result.title == "Predicting Crop Yield From Rainfall Records"
    assert result.description.startswith("We study farms") and result.confidence == "medium"
    assert any("check the title" in w for w in result.warnings)


def test_docx_title_style():
    result = extract("p.docx", docx(("Title", "Heart Disease Prediction"), ("Normal", "Body text.")))
    assert (result.title, result.confidence) == ("Heart Disease Prediction", "high")


def test_text_markdown_and_csv():
    assert extract("a.txt", b"Project Title: Flood Risk Mapping\nMore").title == "Flood Risk Mapping"
    assert extract("a.md", b"intro\n# Air Quality in Delhi\nBody").title == "Air Quality in Delhi"
    result = extract("a.csv", b"title,description\nSolar Power Forecasting,Hourly data\nOther,x\n")
    assert result.title == "Solar Power Forecasting" and result.description == "Hourly data"
    assert any("Only the first" in w for w in result.warnings)


def test_no_title_is_reported_not_invented():
    result = extract("a.txt", b"1234\n5678")
    assert result.title is None and result.confidence == "low" and "type it in" in result.warnings[0]


def entity_docx() -> bytes:
    source, out = zipfile.ZipFile(io.BytesIO(docx(("Normal", "x")))), io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for item in source.infolist():
            data = source.read(item)
            if item.filename == "word/document.xml":
                data = data.replace(b"?>", b'?><!DOCTYPE d [<!ENTITY e SYSTEM "file:///etc/passwd">]>', 1)
            target.writestr(item, data)
    return out.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("x.exe", b"MZ", "not supported"),
        ("noextension", b"x", "not supported"),
        ("x.txt", b"", "empty"),
        ("x.txt", b"%PDF-1.7", "does not match"),
        ("x.pdf", b"plain text", "does not match"),
        ("x.pdf", b"%PDF-1.7 garbage", "damaged"),
        ("x.pdf", pdf(None), "no readable text"),
        ("x.pdf", pdf("Secret title here now", password="pw"), "password-protected"),
        ("x.docx", b"PK\x03\x04junk", "damaged"),
        ("x.docx", b"\xd0\xcf\x11\xe0junk", "password-protected"),
        ("x.docx", entity_docx(), "unsupported XML"),
        ("x.csv", b"a,b\n1,2", "title"),
    ],
)
def test_bad_uploads(name, data, message):
    with pytest.raises(IngestError, match=message):
        extract(name, data)
