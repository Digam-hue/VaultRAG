
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from docx import Document as DocxDocument
from pptx import Presentation
from pptx.util import Inches

from app.services.ingestion_service import IngestionService


def create_docx(path: Path):
    document = DocxDocument()
    document.add_paragraph("Annual leave is 18 days.")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Sick leave"
    table.cell(0, 1).text = "8 days"

    document.save(path)


def create_pptx(path: Path):
    presentation = Presentation()

    slide = presentation.slides.add_slide(
        presentation.slide_layouts[6]
    )

    textbox = slide.shapes.add_textbox(
        Inches(1), Inches(1), Inches(5), Inches(2)
    )
    textbox.text = "Employee notice period is 60 days."

    presentation.save(path)


@pytest.mark.parametrize(
    "extension",
    [".txt", ".docx", ".pptx"],
)
def test_ingest_supported_formats(tmp_path, extension):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    source = documents_dir / f"policy{extension}"

    if extension == ".txt":
        source.write_text(
            "Annual leave is 18 days.",
            encoding="utf-8",
        )
    elif extension == ".docx":
        create_docx(source)
    else:
        create_pptx(source)

    service = IngestionService(
        documents_dir=documents_dir,
    )

    documents = service.ingest_file(source)

    assert documents

    for document in documents:
        metadata = document.metadata

        assert metadata["source"] == f"policy{extension}"
        assert metadata["file_type"] == extension.lstrip(".")
        assert metadata["document_id"]
        assert metadata["content_hash"]
        assert metadata["access_level"] == "public"
        assert "chunk_id" in metadata
        assert "chunk_count" in metadata
        assert "section_index" in metadata


def test_ingest_pdf_preserves_page_metadata(tmp_path, monkeypatch):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    source = documents_dir / "policy.pdf"
    source.write_bytes(b"fake pdf content")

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

    service = IngestionService(
        documents_dir=documents_dir,
    )

    documents = service.ingest_file(source)

    assert len(documents) == 2

    assert documents[0].metadata["page_number"] == 1
    assert documents[1].metadata["page_number"] == 2

    assert all(
        document.metadata["file_type"] == "pdf"
        for document in documents
    )


def test_ingest_preserves_nested_source_path(tmp_path):
    documents_dir = tmp_path / "documents"
    hr_dir = documents_dir / "HR"
    hr_dir.mkdir(parents=True)

    source = hr_dir / "leave_policy.txt"
    source.write_text(
        "Annual leave is 18 days.",
        encoding="utf-8",
    )

    service = IngestionService(
        documents_dir=documents_dir,
    )

    documents = service.ingest_file(source)

    assert documents[0].metadata["source"] == (
        "HR/leave_policy.txt"
    )


def test_same_filename_in_different_folders_has_distinct_ids(tmp_path):
    documents_dir = tmp_path / "documents"

    hr_dir = documents_dir / "HR"
    finance_dir = documents_dir / "Finance"

    hr_dir.mkdir(parents=True)
    finance_dir.mkdir(parents=True)

    hr_file = hr_dir / "report.txt"
    finance_file = finance_dir / "report.txt"

    hr_file.write_text("HR report content.", encoding="utf-8")
    finance_file.write_text(
        "Finance report content.",
        encoding="utf-8",
    )

    service = IngestionService(
        documents_dir=documents_dir,
    )

    hr_documents = service.ingest_file(hr_file)
    finance_documents = service.ingest_file(finance_file)

    assert (
        hr_documents[0].metadata["document_id"]
        != finance_documents[0].metadata["document_id"]
    )


def test_reject_document_without_extractable_text(tmp_path, monkeypatch):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    source = documents_dir / "empty.pdf"
    source.write_bytes(b"fake pdf content")

    reader = MagicMock()
    reader.is_encrypted = False
    reader.pages = []

    monkeypatch.setattr(
        "app.ingestion.loader.PdfReader",
        lambda _: reader,
    )

    service = IngestionService(
        documents_dir=documents_dir,
    )

    with pytest.raises(
        ValueError,
        match="no extractable text",
    ):
        service.ingest_file(source)
