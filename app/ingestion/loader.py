
from pathlib import Path

from docx import Document as DocxDocument
from docx.document import Document as DocxDocumentType
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from pptx import Presentation
from pypdf import PdfReader

from app.ingestion.models import ExtractedSection


def _section(text: str, **metadata) -> ExtractedSection | None:
    text = text.strip()

    if not text:
        return None

    return ExtractedSection(
        text=text,
        metadata=metadata,
    )


def _load_txt(path: Path) -> list[ExtractedSection]:
    text = path.read_text(encoding="utf-8-sig")

    sections = []

    for index, paragraph in enumerate(text.splitlines()):
        extracted = _section(
            paragraph,
            content_type="paragraph",
            section_index=index,
        )

        if extracted:
            sections.append(extracted)

    return sections


def _load_pdf(path: Path) -> list[ExtractedSection]:
    reader = PdfReader(str(path))

    if reader.is_encrypted:
        if not reader.decrypt(""):
            raise ValueError(
                "Encrypted PDF requires a password"
            )

    sections = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        extracted = _section(
            text,
            content_type="page_text",
            page_number=page_number,
            section_index=page_number - 1,
        )

        if extracted:
            sections.append(extracted)

    return sections


def _iter_docx_blocks(parent):
    if isinstance(parent, DocxDocumentType):
        parent_element = parent.element.body
    elif isinstance(parent, _Cell):
        parent_element = parent._tc
    else:
        raise TypeError("Unsupported DOCX container")

    for child in parent_element.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def _load_docx(path: Path) -> list[ExtractedSection]:
    document = DocxDocument(str(path))
    sections = []

    section_index = 0
    table_index = 0

    for block in _iter_docx_blocks(document):
        if isinstance(block, Paragraph):
            text = block.text.strip()

            if not text:
                continue

            extracted = _section(
                text,
                content_type="paragraph",
                section_index=section_index,
                style=block.style.name if block.style else None,
            )

            if extracted:
                sections.append(extracted)
                section_index += 1

        elif isinstance(block, Table):
            for row_index, row in enumerate(block.rows):
                cells = [
                    cell.text.strip()
                    for cell in row.cells
                ]

                row_text = " | ".join(
                    cell for cell in cells if cell
                )

                extracted = _section(
                    row_text,
                    content_type="table_row",
                    section_index=section_index,
                    table_index=table_index,
                    row_index=row_index,
                )

                if extracted:
                    sections.append(extracted)
                    section_index += 1

            table_index += 1

    return sections


def _load_pptx(path: Path) -> list[ExtractedSection]:
    presentation = Presentation(str(path))
    sections = []

    section_index = 0

    for slide_number, slide in enumerate(
        presentation.slides,
        start=1,
    ):
        for shape_index, shape in enumerate(slide.shapes):
            if shape.has_table:
                for row_index, row in enumerate(shape.table.rows):
                    cells = [
                        cell.text.strip()
                        for cell in row.cells
                    ]

                    row_text = " | ".join(
                        cell for cell in cells if cell
                    )

                    extracted = _section(
                        row_text,
                        content_type="table_row",
                        section_index=section_index,
                        slide_number=slide_number,
                        shape_index=shape_index,
                        row_index=row_index,
                    )

                    if extracted:
                        sections.append(extracted)
                        section_index += 1

            elif shape.has_text_frame:
                extracted = _section(
                    shape.text,
                    content_type="slide_text",
                    section_index=section_index,
                    slide_number=slide_number,
                    shape_index=shape_index,
                )

                if extracted:
                    sections.append(extracted)
                    section_index += 1

    return sections


def load_document(
    file_path: str | Path,
) -> list[ExtractedSection]:
    """Extract structured text sections from supported formats."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Document not found: {path}"
        )

    loaders = {
        ".txt": _load_txt,
        ".pdf": _load_pdf,
        ".docx": _load_docx,
        ".pptx": _load_pptx,
    }

    loader = loaders.get(path.suffix.lower())

    if loader is None:
        raise ValueError(
            f"Unsupported document format: {path.suffix}"
        )

    try:
        return loader(path)

    except ValueError:
        raise

    except Exception as exc:
        raise ValueError(
            f"Failed to parse {path.suffix} document: {path.name}"
        ) from exc


def load_text_file(file_path: str) -> str:
    """Backward-compatible TXT-only plain-text loader."""

    path = Path(file_path)

    if path.suffix.lower() != ".txt":
        raise ValueError("Only .txt files are supported")

    return "\n\n".join(
        section.text
        for section in _load_txt(path)
    )
