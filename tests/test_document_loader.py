
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from pptx import Presentation
from pptx.util import Inches

from app.ingestion.loader import load_document


def test_load_txt(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("Annual leave is 18 days.", encoding="utf-8")

    assert load_document(path) == "Annual leave is 18 days."


def test_load_docx_paragraphs_and_tables(tmp_path):
    path = tmp_path / "policy.docx"

    document = DocxDocument()
    document.add_paragraph("Employee Leave Policy")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Annual leave"
    table.cell(0, 1).text = "18 days"

    document.save(path)

    text = load_document(path)

    assert "Employee Leave Policy" in text
    assert "Annual leave" in text
    assert "18 days" in text

from unittest.mock import MagicMock

from app.ingestion.loader import load_document


def test_load_pdf_extracts_page_text(tmp_path, monkeypatch):
    path = tmp_path / "policy.pdf"
    path.write_bytes(b"fake pdf content")

    page1 = MagicMock()
    page1.extract_text.return_value = "Annual leave is 18 days."

    page2 = MagicMock()
    page2.extract_text.return_value = "Sick leave is 8 days."

    reader = MagicMock()
    reader.is_encrypted = False
    reader.pages = [page1, page2]

    monkeypatch.setattr(
        "app.ingestion.loader.PdfReader",
        lambda _: reader,
    )

    text = load_document(path)

    assert "Annual leave is 18 days." in text
    assert "Sick leave is 8 days." in text


def test_load_pdf_skips_empty_pages(tmp_path, monkeypatch):
    path = tmp_path / "policy.pdf"
    path.write_bytes(b"fake pdf content")

    page1 = MagicMock()
    page1.extract_text.return_value = "Policy information."

    page2 = MagicMock()
    page2.extract_text.return_value = ""

    reader = MagicMock()
    reader.is_encrypted = False
    reader.pages = [page1, page2]

    monkeypatch.setattr(
        "app.ingestion.loader.PdfReader",
        lambda _: reader,
    )

    text = load_document(path)

    assert "Policy information." in text
    assert text.count("Policy information.") == 1
def test_load_pptx_slides(tmp_path):
    path = tmp_path / "strategy.pptx"

    presentation = Presentation()
    slide = presentation.slides.add_slide(
        presentation.slide_layouts[6]
    )

    textbox = slide.shapes.add_textbox(
        Inches(1), Inches(1), Inches(5), Inches(1)
    )
    textbox.text = "Quarterly Strategy"

    presentation.save(path)

    text = load_document(path)

    assert "Slide 1" in text
    assert "Quarterly Strategy" in text


def test_reject_unsupported_format(tmp_path):
    path = tmp_path / "policy.xlsx"
    path.write_text("Not supported", encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="Unsupported document format",
    ):
        load_document(path)


def test_reject_missing_file(tmp_path):
    path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        load_document(path)
