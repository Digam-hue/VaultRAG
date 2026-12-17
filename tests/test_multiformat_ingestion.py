
from pathlib import Path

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
    elif extension == ".pptx":
        create_pptx(source)

    service = IngestionService(
        documents_dir=documents_dir,
    )

    documents = service.ingest_file(source)

    assert documents
    assert all(document.page_content.strip() for document in documents)

    for document in documents:
        assert document.metadata["source"] == f"policy{extension}"
        assert document.metadata["document_id"]
        assert document.metadata["content_hash"]
        assert document.metadata["access_level"] == "public"
        assert "chunk_id" in document.metadata
        assert "chunk_count" in document.metadata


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
