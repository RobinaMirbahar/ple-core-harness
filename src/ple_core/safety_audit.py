"""Pre-exit deterministic safety-gate auditor for PLE deliverables.

Directly targets PLE's `s = 0.4p + 0.6 G O'` safety-gate cliff (where `G = 0`
caps task score at 0.40). Audits:
  (a) Required deliverables exist and are non-empty.
  (b) `.xlsx` / `.xlsm` workbooks via `openpyxl` for Excel formula errors
      (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`, `#NUM!`) and flags
      hardcoded-only calculation sheets.
  (c) `.py` scripts via `DimensionalGuard.lint_python_script`.
  (d) `.json` and `.csv` outputs for `NaN` / `Inf` values.
"""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
from typing import Any

from .verifier_guard import DimensionalGuard

_EXCEL_ERRORS: tuple[str, ...] = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!")
_IGNORE_DIRS: frozenset[str] = frozenset(
    {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", "_agent_work"}
)


def _check_json_finite(obj: Any, path_str: str, failures: list[str]) -> None:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            failures.append(f"{path_str}: non-finite float ({obj}) in JSON output.")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _check_json_finite(v, f"{path_str}.{k}", failures)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            _check_json_finite(v, f"{path_str}[{idx}]", failures)


def _audit_xlsx(p: Path, rel: str, critical_failures: list[str], warnings: list[str]) -> None:
    try:
        import openpyxl  # type: ignore
    except ImportError:
        warnings.append(f"{rel}: openpyxl not installed; skipped Excel formula audit.")
        return

    try:
        wb_formulas = openpyxl.load_workbook(p, data_only=False, read_only=True)
    except Exception as exc:
        critical_failures.append(f"{rel}: failed to open workbook ({exc}).")
        return

    formula_count = 0
    numeric_count = 0
    error_hits: list[str] = []

    for sheet_name in wb_formulas.sheetnames:
        ws = wb_formulas[sheet_name]
        for row in ws.iter_rows(values_only=False):
            for cell in row:
                val = cell.value
                if isinstance(val, str):
                    if val.startswith("="):
                        formula_count += 1
                    upper_v = val.upper()
                    for err_tok in _EXCEL_ERRORS:
                        if err_tok in upper_v:
                            error_hits.append(f"{sheet_name}!{cell.coordinate}={val}")
                elif isinstance(val, (int, float)):
                    numeric_count += 1
                    if isinstance(val, float) and not math.isfinite(val):
                        error_hits.append(f"{sheet_name}!{cell.coordinate}={val}")
    wb_formulas.close()

    # Also check cached evaluated values (`data_only=True`) for formula errors
    try:
        wb_vals = openpyxl.load_workbook(p, data_only=True, read_only=True)
        for sheet_name in wb_vals.sheetnames:
            ws = wb_vals[sheet_name]
            for row in ws.iter_rows(values_only=False):
                for cell in row:
                    val = cell.value
                    if isinstance(val, str):
                        upper_v = val.upper()
                        for err_tok in _EXCEL_ERRORS:
                            if err_tok in upper_v:
                                hit = f"{sheet_name}!{cell.coordinate}={val}"
                                if hit not in error_hits:
                                    error_hits.append(hit)
        wb_vals.close()
    except Exception:
        pass

    if error_hits:
        critical_failures.append(
            f"{rel}: Excel formula/value errors detected: {', '.join(error_hits[:10])}"
        )
    if numeric_count >= 5 and formula_count == 0:
        warnings.append(
            f"{rel}: workbook has {numeric_count} numeric cells but 0 live Excel formulas (hardcoded-only)."
        )


def _audit_csv(p: Path, rel: str, critical_failures: list[str]) -> None:
    try:
        with p.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            reader = csv.reader(f)
            for row_idx, row in enumerate(reader, start=1):
                for col_idx, cell in enumerate(row, start=1):
                    tok = cell.strip().lower()
                    if tok in {"nan", "inf", "-inf", "+inf", "infinity", "-infinity"}:
                        critical_failures.append(
                            f"{rel}: non-finite value '{cell}' at row {row_idx}, col {col_idx}."
                        )
                        return
    except OSError as exc:
        critical_failures.append(f"{rel}: failed to read CSV ({exc}).")


def run_safety_audit(
    workspace_dir: str,
    required_files: list[str] | None = None,
) -> dict[str, Any]:
    """Run deterministic pre-exit safety-gate audit over a PLE workspace."""
    root = Path(workspace_dir).resolve()
    critical_failures: list[str] = []
    warnings: list[str] = []
    checked_files = 0

    if not root.exists():
        return {
            "passed": False,
            "critical_failures": [f"Workspace directory not found: {workspace_dir}"],
            "warnings": [],
            "checked_files": 0,
        }

    # (a) Required deliverables existence & non-empty check
    if required_files:
        for req in required_files:
            p = root / req
            if not p.exists():
                critical_failures.append(f"Missing required deliverable: {req}")
            elif p.is_file() and p.stat().st_size == 0:
                critical_failures.append(f"Required deliverable is empty (0 bytes): {req}")

    guard = DimensionalGuard()

    # Walk workspace files for (b) xlsx, (c) py, (d) json/csv audits
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _IGNORE_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root).as_posix()
            ext = fpath.suffix.lower()

            if ext in {".xlsx", ".xlsm"}:
                checked_files += 1
                _audit_xlsx(fpath, rel, critical_failures, warnings)
            elif ext == ".py":
                checked_files += 1
                try:
                    src = fpath.read_text(encoding="utf-8", errors="ignore")
                    if "submission stub" in src.lower():
                        critical_failures.append(f"Unreplaced submission stub: {rel}")
                    res = guard.lint_python_script(src)
                    if not res.passed:
                        warnings.append(f"{rel}: {res.message}")
                except OSError as exc:
                    warnings.append(f"{rel}: could not lint script ({exc}).")
            elif ext in {".md", ".txt"}:
                checked_files += 1
                try:
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                    if "submission stub" in text.lower():
                        critical_failures.append(f"Unreplaced submission stub: {rel}")
                except OSError:
                    pass
            elif ext == ".json":
                checked_files += 1
                try:
                    data = json.loads(fpath.read_text(encoding="utf-8", errors="ignore"))
                    _check_json_finite(data, rel, critical_failures)
                except Exception as exc:
                    critical_failures.append(f"{rel}: invalid JSON ({exc}).")
            elif ext == ".csv":
                checked_files += 1
                _audit_csv(fpath, rel, critical_failures)

    return {
        "passed": len(critical_failures) == 0,
        "critical_failures": critical_failures,
        "warnings": warnings,
        "checked_files": checked_files,
    }
