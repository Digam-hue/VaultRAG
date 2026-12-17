
from pathlib import Path

from docx import Document as DocxDocument
from docx.document import Document as DocxDocumentType
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from pptx import Presentation
from pypdf import PdfReader


def _load_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _load_pdf(path: Path) -> str:
    reader = PdfReader(str(path))

    if reader.is_encrypted:
        if not reader.decrypt(""):
            raise ValueError("Encrypted PDF requires a password")

    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        if text.strip():
            pages.append(text.strip())

    return "\n\n".join(pages)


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


def _load_docx(path: Path) -> str:
    document = DocxDocument(str(path))
    content = []

    for block in _iter_docx_blocks(document):
        if isinstance(block, Paragraph):
            text = block.text.strip()

            if text:
                content.append(text)

        elif isinstance(block, Table):
            for row in block.rows:
                cells = [
                    cell.text.strip()
                    for cell in row.cells
                ]

                row_text = " | ".join(
                    cell for cell in cells if cell
                )

                if row_text:
                    content.append(row_text)

    return "\n\n".join(content)


def _load_pptx(path: Path) -> str:
    presentation = Presentation(str(path))
    slides_content = []

    for slide_number, slide in enumerate(
        presentation.slides,
        start=1,
    ):
        slide_parts = []

        for shape in slide.shapes:
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [
                        cell.text.strip()
                        for cell in row.cells
                    ]

                    row_text = " | ".join(
                        cell for cell in cells if cell
                    )

                    if row_text:
                        slide_parts.append(row_text)

            elif shape.has_text_frame:
                text = shape.text.strip()

                if text:
                    slide_parts.append(text)

        if slide_parts:
            slides_content.append(
                f"Slide {slide_number}\n"
                + "\n".join(slide_parts)
            )

    return "\n\n".join(slides_content)


def load_document(file_path: str | Path) -> str:
    """
    Extract text from supported document formats.
    Returns one common text representation.
    """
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
    """Backward-compatible TXT-only loader."""
    path = Path(file_path)

    if path.suffix.lower() != ".txt":
        raise ValueError("Only .txt files are supported")

    return _load_txt(path)
