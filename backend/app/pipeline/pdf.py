"""PDF pages → images, so each page goes through the normal image pipeline (and its EXIF/size guards)."""

from __future__ import annotations

import io

from app.core.config import get_settings
from app.core.errors import AppError

PDF_MAGIC = b"%PDF-"


def is_pdf(raw: bytes) -> bool:
    return raw[:1024].lstrip().startswith(PDF_MAGIC)


def render_pages(raw: bytes) -> list[bytes]:
    """PNG bytes per page, long edge at the model's working size. Blocking: call from a thread."""
    import pypdfium2 as pdfium

    s = get_settings()
    try:
        pdf = pdfium.PdfDocument(raw)
    except pdfium.PdfiumError as exc:
        msg = (
            "The PDF is password-protected."
            if "password" in str(exc).lower()
            else "The PDF could not be read."
        )
        raise AppError("DECODE_FAILED", msg, 415) from None
    try:
        n = len(pdf)
        if n == 0:
            raise AppError("EMPTY_FILE", "The PDF has no pages.", 400)
        if n > s.max_pdf_pages:
            raise AppError(
                "TOO_MANY_PAGES", f"PDFs can have at most {s.max_pdf_pages} pages; this one has {n}.", 413
            )
        out = []
        for i in range(n):
            page = pdf[i]
            w, h = page.get_size()  # points (1/72 in)
            scale = min(s.model_long_edge / max(w, h, 1), 4.0)
            img = page.render(scale=scale, draw_annots=True).to_pil().convert("RGB")
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
            out.append(buf.getvalue())
            page.close()
        return out
    finally:
        pdf.close()
