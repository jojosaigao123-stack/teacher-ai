"""Text extraction from various document formats."""

from pathlib import Path

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from openpyxl import load_workbook
from PIL import Image


def extract_pdf(file_path: str) -> str:
    doc = fitz.open(file_path)
    pages = []
    for page in doc:
        text = page.get_text("text")
        if text.strip():
            pages.append(text)
        else:
            # fallback: OCR-like extraction via image rendering
            pix = page.get_pixmap(dpi=200)
            img_path = file_path + f"_page_{page.number}.png"
            pix.save(img_path)
            pages.append(f"[IMAGE PAGE {page.number + 1}: saved to {img_path}]")
    doc.close()
    return "\n\n---PAGE BREAK---\n\n".join(pages)


def extract_docx(file_path: str) -> str:
    doc = DocxDocument(file_path)
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            prefix = ""
            if para.style and para.style.name:
                style_name = para.style.name
                if "Heading 1" in style_name:
                    prefix = "# "
                elif "Heading 2" in style_name:
                    prefix = "## "
                elif "Heading 3" in style_name:
                    prefix = "### "
            parts.append(prefix + para.text)

    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        parts.append("\n".join(rows))

    return "\n\n".join(parts)


def extract_xlsx(file_path: str) -> str:
    wb = load_workbook(file_path, read_only=True, data_only=True)
    parts = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) if c is not None else "" for c in row]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            parts.append(f"=== Sheet: {sheet_name} ===\n" + "\n".join(rows))
    wb.close()
    return "\n\n".join(parts)


def extract_image(file_path: str) -> str:
    img = Image.open(file_path)
    w, h = img.size
    return (
        f"[IMAGE: {Path(file_path).name}, {w}x{h}px]\n"
        "Note: For actual knowledge extraction from images, "
        "integrate an OCR service (e.g., PaddleOCR, Tesseract, or cloud OCR API).\n"
        "This placeholder indicates the image was received."
    )


EXTRACTOR_MAP = {
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".doc": extract_docx,
    ".xlsx": extract_xlsx,
    ".xls": extract_xlsx,
    ".png": extract_image,
    ".jpg": extract_image,
    ".jpeg": extract_image,
    ".bmp": extract_image,
    ".tiff": extract_image,
}


def extract_text(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    extractor = EXTRACTOR_MAP.get(ext)
    if not extractor:
        raise ValueError(f"Unsupported file type: {ext}")
    return extractor(file_path)
