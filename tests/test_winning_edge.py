"""Unit tests for PLE-Core Winning-Edge modules (VerifiedFactsLedger & run_safety_audit)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ple_core.facts_ledger import VerifiedFactsLedger
from ple_core.safety_audit import run_safety_audit


def test_verified_facts_ledger_roundtrip_and_prompt(tmp_path: Path) -> None:
    ledger = VerifiedFactsLedger()
    ledger.record_fact(
        key="base_shear_V",
        value=420.5,
        unit="kip",
        source_file="geotech_report.pdf",
        citation="p.14, Table 3",
        verified=True,
    )
    ledger.add_constraint("Drift ratio <= 0.020 per ASCE 7-22 Table 12.12-1")
    ledger.add_risk("Verify soil Site Class D vs E with RFI-004")

    prompt = ledger.to_compact_prompt(max_chars=3000)
    assert "VERIFIED_FACTS_LEDGER" in prompt
    assert "base_shear_V = 420.5 kip" in prompt
    assert "geotech_report.pdf | p.14, Table 3" in prompt
    assert "ASCE 7-22" in prompt

    save_path = tmp_path / "ledger.json"
    ledger.save_json(save_path)
    loaded = VerifiedFactsLedger.load_json(save_path)
    assert loaded.facts["base_shear_V"].value == 420.5
    assert loaded.constraints == ledger.constraints
    assert loaded.open_risks == ledger.open_risks


def test_safety_audit_catches_xlsx_formula_error_and_nan(tmp_path: Path) -> None:
    # 1. Create an .xlsx workbook with a #REF! formula error
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Loads"
    ws["A1"] = "Total"
    ws["B1"] = "=#REF!+10"
    xlsx_path = tmp_path / "takeoff.xlsx"
    wb.save(xlsx_path)

    # 2. Create a CSV containing NaN
    (tmp_path / "results.csv").write_text("id,val\n1,NaN\n", encoding="utf-8")

    # 3. Create a Python script with unguarded magic unit factor
    (tmp_path / "calc.py").write_text("m = ft * 0.3048\n", encoding="utf-8")

    report = run_safety_audit(
        str(tmp_path), required_files=["takeoff.xlsx", "missing_memo.pdf"]
    )
    assert report["passed"] is False
    assert report["checked_files"] >= 3
    joined_crit = "\n".join(report["critical_failures"])
    assert "#REF!" in joined_crit
    assert "NaN" in joined_crit
    assert "missing_memo.pdf" in joined_crit
    assert any("calc.py" in w for w in report["warnings"])


def test_safety_audit_passes_clean_workspace(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = 10
    ws["A2"] = 20
    ws["A3"] = "=SUM(A1:A2)"
    wb.save(tmp_path / "clean.xlsx")

    (tmp_path / "summary.json").write_text(json.dumps({"dcr": 0.82}), encoding="utf-8")

    report = run_safety_audit(str(tmp_path), required_files=["clean.xlsx", "summary.json"])
    assert report["passed"] is True
    assert report["critical_failures"] == []


def test_safety_audit_catches_submission_stub(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    (out_dir / "route_plan.py").write_text("# TODO: Submission stub — replace me\n", encoding="utf-8")
    (out_dir / "memo.md").write_text("This is a submission stub.\n", encoding="utf-8")

    report = run_safety_audit(str(tmp_path))
    assert report["passed"] is False
    assert "Unreplaced submission stub: output/route_plan.py" in report["critical_failures"]
    assert "Unreplaced submission stub: output/memo.md" in report["critical_failures"]
