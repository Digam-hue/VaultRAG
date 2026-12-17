
from unittest.mock import MagicMock

import pytest
from docx import Document as DocxDocument
from pptx import Presentation
from pptx.util import Inches

from app.ingestion.loader import load_document


def test_load_txt_preserves_paragraph_sections(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text(
        "First paragraph.\nSecond paragraph.",
        encoding="utf-8",
    )

    sections = load_document(path)

    assert len(sections) == 2
    assert sections[0].text == "First paragraph."
    assert sections[1].text == "Second paragraph."
    assert sections[0].metadata["content_type"] == "paragraph"


def test_load_pdf_preserves_page_numbers(tmp_path, monkeypatch):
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

    sections = load_document(path)

    assert len(sections) == 2
    assert sections[0].metadata["page_number"] == 1
    assert sections[1].metadata["page_number"] == 2
    assert sections[0].text == "Annual leave is 18 days."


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

    sections = load_document(path)

    assert len(sections) == 1
    assert sections[0].metadata["page_number"] == 1


def test_load_docx_preserves_paragraph_and_table_metadata(tmp_path):
    path = tmp_path / "policy.docx"

    document = DocxDocument()
    document.add_paragraph("Employee Leave Policy")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Annual leave"
    table.cell(0, 1).text = "18 days"

    document.save(path)

    sections = load_document(path)

    assert any(
        section.text == "Employee Leave Policy"
        and section.metadata["content_type"] == "paragraph"
        for section in sections
    )

    assert any(
        "Annual leave" in section.text
        and "18 days" in section.text
        and section.metadata["content_type"] == "table_row"
        and section.metadata["table_index"] == 0
        for section in sections
    )


def test_load_pptx_preserves_slide_numbers(tmp_path):
    path = tmp_path / "strategy.pptx"

    presentation = Presentation()

    for text in ["First slide content", "Second slide content"]:
        slide = presentation.slides.add_slide(
            presentation.slide_layouts[6]
        )

        textbox = slide.shapes.add_textbox(
            Inches(1), Inches(1), Inches(5), Inches(2)
        )
        textbox.text = text

    presentation.save(path)

    sections = load_document(path)

    assert any(
        section.metadata.get("slide_number") == 1
        and section.text == "First slide content"
        for section in sections
    )

    assert any(
        section.metadata.get("slide_number") == 2
        and section.text == "Second slide content"
        for section in sections
    )


def test_reject_unsupported_format(tmp_path):
    path = tmp_path / "policy.xlsx"
    path.write_text("Not supported", encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="Unsupported document format",
    ):
        load_document(path)


def test_reject_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_document(tmp_path / "missing.pdf")


def test_reject_encrypted_pdf(tmp_path, monkeypatch):
    path = tmp_path / "encrypted.pdf"
    path.write_bytes(b"fake pdf content")

    reader = MagicMock()
    reader.is_encrypted = True
    reader.decrypt.return_value = 0

    monkeypatch.setattr(
        "app.ingestion.loader.PdfReader",
        lambda _: reader,
    )

    with pytest.raises(
        ValueError,
        match="Encrypted PDF requires a password",
    ):
        load_document(path)
