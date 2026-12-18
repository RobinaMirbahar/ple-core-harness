"""Phase 0: Zero-LLM deterministic workspace indexer for PLE tasks.

Scans a Harbor task workspace, classifies engineering artifacts (CAD/DXF,
BIM/IFC, PDFs, spreadsheets, emails/RFIs, scripts, images), extracts
lightweight metadata without LLM calls, and emits a compact structured
manifest suitable for prefix-stable prompting.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".venv",
        "venv",
        "node_modules",
        "_agent_work",
    }
)

_EXT_CATEGORY: dict[str, str] = {
    # CAD / BIM
    ".dxf": "cad_dxf",
    ".dwg": "cad_dxf",
    ".ifc": "bim_ifc",
    ".rvt": "bim_ifc",
    ".step": "cad_dxf",
    ".stp": "cad_dxf",
    ".iges": "cad_dxf",
    ".stl": "cad_dxf",
    # PDFs
    ".pdf": "pdf_document",
    # Spreadsheets & tabular
    ".xlsx": "spreadsheet",
    ".xlsm": "spreadsheet",
    ".xls": "spreadsheet",
    ".csv": "spreadsheet",
    ".tsv": "spreadsheet",
    # Emails / RFIs
    ".eml": "email_rfi",
    ".msg": "email_rfi",
    # Scripts / solvers
    ".py": "code_script",
    ".sh": "code_script",
    ".m": "code_script",
    ".inp": "code_script",
    ".idf": "code_script",
    ".cir": "code_script",
    ".sp": "code_script",
    # Images / scanned drawings
    ".png": "image_drawing",
    ".jpg": "image_drawing",
    ".jpeg": "image_drawing",
    ".tif": "image_drawing",
    ".tiff": "image_drawing",
    ".bmp": "image_drawing",
    ".svg": "image_drawing",
    # Docs & structured text
    ".txt": "data_text",
    ".md": "data_text",
    ".json": "data_text",
    ".yaml": "data_text",
    ".yml": "data_text",
    ".xml": "data_text",
    ".docx": "data_text",
    ".doc": "data_text",
}

_RFI_NAME_RE = re.compile(r"(rfi|email|correspondence|memo|submittal|addendum)", re.IGNORECASE)


@dataclass
class FileEntry:
    """Metadata for a single file in the engineering workspace."""

    rel_path: str
    category: str
    size_bytes: int
    ext: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkspaceManifest:
    """Compact deterministic inventory of a PLE task workspace."""

    root_dir: str
    file_count: int
    total_bytes: int
    category_counts: dict[str, int]
    estimated_complexity: str  # "low" | "medium" | "high"
    files: list[FileEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def to_prompt_summary(self, max_chars: int = 4000) -> str:
        """Render a deterministic, prefix-stable summary for the LLM."""
        lines: list[str] = [
            f"WORKSPACE_MANIFEST (files={self.file_count}, "
            f"size={self.total_bytes / 1024:.1f}KB, "
            f"complexity={self.estimated_complexity})",
            "CATEGORIES: "
            + ", ".join(f"{k}={v}" for k, v in sorted(self.category_counts.items())),
            "FILES:",
        ]
        for entry in self.files:
            meta_str = ""
            if entry.metadata:
                compact = ", ".join(f"{k}={v}" for k, v in sorted(entry.metadata.items()))
                meta_str = f" [{compact}]"
            lines.append(
                f"  - {entry.rel_path} ({entry.category}, {entry.size_bytes}B){meta_str}"
            )
        text = "\n".join(lines)
        if len(text) > max_chars:
            return text[: max_chars - 32] + "\n... [manifest truncated]"
        return text


def _classify_file(path: Path) -> str:
    ext = path.suffix.lower()
    cat = _EXT_CATEGORY.get(ext, "other")
    if cat == "data_text" and _RFI_NAME_RE.search(path.name):
        return "email_rfi"
    return cat


def _extract_light_metadata(path: Path, category: str) -> dict[str, Any]:
    """Best-effort, zero-LLM metadata extraction with graceful fallbacks."""
    meta: dict[str, Any] = {}
    try:
        if category == "spreadsheet" and path.suffix.lower() in {".csv", ".tsv"}:
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                header = f.readline().strip()
                if header:
                    delim = "\t" if path.suffix.lower() == ".tsv" else ","
                    cols = [c.strip() for c in header.split(delim) if c.strip()]
                    meta["columns"] = len(cols)
                    meta["header_preview"] = cols[:6]
        elif category == "spreadsheet" and path.suffix.lower() in {".xlsx", ".xlsm"}:
            try:
                import openpyxl  # type: ignore

                wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
                meta["sheets"] = list(wb.sheetnames)[:10]
                wb.close()
            except Exception:
                pass
        elif category == "pdf_document":
            try:
                import fitz  # type: ignore

                with fitz.open(path) as doc:
                    meta["pages"] = len(doc)
            except Exception:
                pass
        elif category == "email_rfi":
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                for _ in range(15):
                    line = f.readline()
                    if not line:
                        break
                    if line.lower().startswith("subject:"):
                        meta["subject"] = line.split(":", 1)[1].strip()[:80]
                        break
        elif category == "bim_ifc":
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                head = f.read(512)
                m = re.search(r"FILE_SCHEMA\s*\(\s*\('([^']+)'\)", head)
                if m:
                    meta["ifc_schema"] = m.group(1)
    except OSError:
        pass
    return meta


def _estimate_complexity(file_count: int, total_bytes: int, counts: dict[str, int]) -> str:
    heavy_modalities = (
        counts.get("cad_dxf", 0)
        + counts.get("bim_ifc", 0)
        + counts.get("pdf_document", 0)
    )
    if file_count >= 30 or total_bytes >= 50 * 1024 * 1024 or heavy_modalities >= 8:
        return "high"
    if file_count >= 10 or total_bytes >= 5 * 1024 * 1024 or heavy_modalities >= 2:
        return "medium"
    return "low"


def index_workspace(
    root_dir: str | Path,
    ignore_dirs: set[str] | frozenset[str] | None = None,
) -> WorkspaceManifest:
    """Deterministically scan and index a PLE task workspace."""
    root = Path(root_dir).resolve()
    ignored = set(DEFAULT_IGNORE_DIRS) if ignore_dirs is None else set(ignore_dirs)

    entries: list[FileEntry] = []
    category_counts: dict[str, int] = {}
    total_bytes = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ignored)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            rel = fpath.relative_to(root).as_posix()
            cat = _classify_file(fpath)
            meta = _extract_light_metadata(fpath, cat)
            entries.append(
                FileEntry(
                    rel_path=rel,
                    category=cat,
                    size_bytes=size,
                    ext=fpath.suffix.lower(),
                    metadata=meta,
                )
            )
            category_counts[cat] = category_counts.get(cat, 0) + 1
            total_bytes += size

    complexity = _estimate_complexity(len(entries), total_bytes, category_counts)
    return WorkspaceManifest(
        root_dir=root.as_posix(),
        file_count=len(entries),
        total_bytes=total_bytes,
        category_counts=category_counts,
        estimated_complexity=complexity,
        files=entries,
    )
