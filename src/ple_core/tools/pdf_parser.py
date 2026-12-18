"""Deterministic PDF text/table extraction and ROI cropping for PLE-Core.

Uses `pymupdf` (`fitz`) and `pdfplumber` when installed, with graceful
ImportError fallbacks so the module remains importable in minimal environments.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def parse_pdf(path: str, pages: list[int] | None = None) -> dict[str, Any]:
    """Extract text, page metadata, and tables from a PDF document.

    Args:
        path: Path to the PDF file.
        pages: Optional 1-indexed list of page numbers to extract. If None,
            extracts up to the first 25 pages to protect context budgets.
    """
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"File not found: {path}", "path": path}

    fitz = None
    pdfplumber = None
    try:
        import fitz as _fitz  # type: ignore

        fitz = _fitz
    except ImportError:
        pass
    try:
        import pdfplumber as _pdfplumber  # type: ignore

        pdfplumber = _pdfplumber
    except ImportError:
        pass

    if fitz is not None:
        try:
            doc = fitz.open(str(p))
        except Exception as exc:
            return {"ok": False, "backend": "pymupdf", "path": p.as_posix(), "error": str(exc)}

        total_pages = len(doc)
        target_pages = (
            [pg for pg in pages if 1 <= pg <= total_pages]
            if pages is not None
            else list(range(1, min(total_pages, 25) + 1))
        )

        extracted_pages: list[dict[str, Any]] = []
        for pg_num in target_pages:
            page = doc[pg_num - 1]
            text = page.get_text("text").strip()
            images = page.get_images(full=False)
            drawings = page.get_drawings()
            extracted_pages.append(
                {
                    "page": pg_num,
                    "width": float(page.rect.width),
                    "height": float(page.rect.height),
                    "image_count": len(images),
                    "vector_drawing_count": len(drawings),
                    "text": text,
                }
            )
        doc.close()

        # Optional table extraction via pdfplumber if available
        if pdfplumber is not None and target_pages:
            try:
                with pdfplumber.open(str(p)) as pl_doc:
                    for item in extracted_pages:
                        pl_page = pl_doc.pages[item["page"] - 1]
                        tables = pl_page.extract_tables() or []
                        if tables:
                            item["tables"] = tables[:5]
            except Exception:
                pass

        return {
            "ok": True,
            "backend": "pymupdf+pdfplumber" if pdfplumber is not None else "pymupdf",
            "path": p.as_posix(),
            "total_pages": total_pages,
            "pages_extracted": target_pages,
            "pages": extracted_pages,
        }

    if pdfplumber is not None:
        try:
            with pdfplumber.open(str(p)) as pl_doc:
                total_pages = len(pl_doc.pages)
                target_pages = (
                    [pg for pg in pages if 1 <= pg <= total_pages]
                    if pages is not None
                    else list(range(1, min(total_pages, 25) + 1))
                )
                extracted_pages = []
                for pg_num in target_pages:
                    pl_page = pl_doc.pages[pg_num - 1]
                    extracted_pages.append(
                        {
                            "page": pg_num,
                            "width": float(pl_page.width),
                            "height": float(pl_page.height),
                            "text": (pl_page.extract_text() or "").strip(),
                            "tables": (pl_page.extract_tables() or [])[:5],
                        }
                    )
            return {
                "ok": True,
                "backend": "pdfplumber",
                "path": p.as_posix(),
                "total_pages": total_pages,
                "pages_extracted": target_pages,
                "pages": extracted_pages,
            }
        except Exception as exc:
            return {"ok": False, "backend": "pdfplumber", "path": p.as_posix(), "error": str(exc)}

    # Pure-Python fallback when neither pymupdf nor pdfplumber is installed
    raw_size = p.stat().st_size
    return {
        "ok": True,
        "backend": "fallback_metadata_only",
        "path": p.as_posix(),
        "size_bytes": raw_size,
        "total_pages": None,
        "pages": [],
        "warning": "Neither pymupdf (fitz) nor pdfplumber is installed.",
    }


def crop_pdf_roi(
    path: str,
    page: int,
    bbox: tuple[float, float, float, float],
    dpi: int = 200,
    out_path: str | None = None,
) -> dict[str, Any]:
    """Render a high-DPI PNG crop of a specific PDF page region (1-indexed page).

    Args:
        path: Path to the PDF file.
        page: 1-indexed page number.
        bbox: (x0, y0, x1, y1) bounding box in PDF points.
        dpi: Render resolution (default 200 DPI).
        out_path: Optional output PNG path; defaults to `<pdf_stem>_p<page>_roi.png`
            next to the PDF.
    """
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"File not found: {path}", "path": path}

    try:
        import fitz  # type: ignore
    except ImportError:
        return {
            "ok": False,
            "backend": "unavailable",
            "path": p.as_posix(),
            "error": "pymupdf (fitz) is required for crop_pdf_roi.",
        }

    try:
        doc = fitz.open(str(p))
        if page < 1 or page > len(doc):
            doc.close()
            return {
                "ok": False,
                "backend": "pymupdf",
                "error": f"Page {page} out of range (1..{len(doc)}).",
            }
        pg = doc[page - 1]
        clip = fitz.Rect(*bbox)
        pix = pg.get_pixmap(dpi=dpi, clip=clip)
        target = Path(out_path) if out_path else p.with_name(f"{p.stem}_p{page}_roi.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(target))
        width, height = pix.width, pix.height
        doc.close()
        return {
            "ok": True,
            "backend": "pymupdf",
            "path": p.as_posix(),
            "page": page,
            "bbox": list(bbox),
            "dpi": dpi,
            "out_path": target.as_posix(),
            "width_px": width,
            "height_px": height,
        }
    except Exception as exc:
        return {"ok": False, "backend": "pymupdf", "path": p.as_posix(), "error": str(exc)}
