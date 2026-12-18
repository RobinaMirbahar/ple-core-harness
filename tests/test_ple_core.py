"""Fast unit tests for PLE-Core deterministic & Pareto modules (Windows-safe)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

# Ensure `src/` is importable even before editable install
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ple_core.indexer import index_workspace
from ple_core.router import ComputeBudget, ComputeRouter
from ple_core.verifier_guard import DimensionalGuard, EngineeringVerifier


def test_indexer_classifies_engineering_workspace(tmp_path: Path) -> None:
    (tmp_path / "structural.dxf").write_text("0\nSECTION\n2\nHEADER\n", encoding="utf-8")
    (tmp_path / "model.ifc").write_text(
        "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\n", encoding="utf-8"
    )
    (tmp_path / "loads.csv").write_text("member,dead_kip,live_kip\nB1,12.5,8.0\n", encoding="utf-8")
    (tmp_path / "RFI_004.txt").write_text("Subject: Clarify seismic base shear\nBody\n", encoding="utf-8")
    (tmp_path / "spec.pdf").write_bytes(b"%PDF-1.4\n%fake\n")
    (tmp_path / "calc.py").write_text("x = 1\n", encoding="utf-8")

    manifest = index_workspace(tmp_path)
    assert manifest.file_count == 6
    assert manifest.category_counts["cad_dxf"] == 1
    assert manifest.category_counts["bim_ifc"] == 1
    assert manifest.category_counts["spreadsheet"] == 1
    assert manifest.category_counts["email_rfi"] == 1
    assert manifest.category_counts["pdf_document"] == 1
    assert manifest.category_counts["code_script"] == 1
    assert manifest.estimated_complexity == "medium"

    summary = manifest.to_prompt_summary()
    assert "WORKSPACE_MANIFEST" in summary
    assert "structural.dxf" in summary
    assert "IFC4" in summary


def test_dimensional_guard_fallback_and_lint() -> None:
    guard = DimensionalGuard(force_fallback=True)
    assert guard.backend == "pure_python"

    ok = guard.check_unit_compatibility("kip", "kN")
    assert ok.passed is True

    bad = guard.check_unit_compatibility("psi", "kW")
    assert bad.passed is False

    ft_to_m = guard.convert_value(10.0, "ft", "m")
    assert math.isclose(ft_to_m, 3.048, rel_tol=1e-6)

    bad_script = "length_m = length_ft * 0.3048\n"
    assert guard.lint_python_script(bad_script).passed is False

    good_script = "import pint\nureg = pint.UnitRegistry()\nlength_m = (10 * ureg.ft).to('m')\n"
    assert guard.lint_python_script(good_script).passed is True


def test_engineering_verifier_deliverables_and_sanity(tmp_path: Path) -> None:
    (tmp_path / "report.md").write_text("# Final Report\n", encoding="utf-8")
    (tmp_path / "empty.csv").write_text("", encoding="utf-8")

    verifier = EngineeringVerifier()
    res_ok = verifier.check_deliverables(tmp_path, ["report.md"])
    assert res_ok.passed is True

    res_fail = verifier.check_deliverables(tmp_path, ["report.md", "empty.csv", "missing.xlsx"])
    assert res_fail.passed is False
    assert "missing.xlsx" in res_fail.details["missing"]
    assert "empty.csv" in res_fail.details["empty"]

    assert verifier.check_dual_path_tolerance(105.0, 100.0, rel_tol=0.20).passed is True
    assert verifier.check_dual_path_tolerance(140.0, 100.0, rel_tol=0.20).passed is False
    assert verifier.check_bounds(0.85, low=0.0, high=1.0, label="DCR").passed is True
    assert verifier.check_bounds(1.15, low=0.0, high=1.0, label="DCR").passed is False


def test_compute_router_modulation_stall_and_early_exit() -> None:
    router = ComputeRouter(stall_window=2)
    budget = ComputeBudget(max_usd=10.0, max_steps=50)

    # Lightweight extraction -> low
    d1 = router.select_compute(phase="extract", complexity="low", budget=budget)
    assert d1.thinking_level == "low"
    assert d1.mode == "fast"
    assert d1.should_early_exit is False

    # Planning -> high
    d2 = router.select_compute(phase="plan", complexity="high", budget=budget)
    assert d2.thinking_level == "high"
    assert d2.mode == "deep"

    # Stall detection & escalation to xhigh
    router.record_step(budget, cost_usd=0.5, tool_signature="run_py:SyntaxError", failed=True)
    router.record_step(budget, cost_usd=0.5, tool_signature="run_py:SyntaxError", failed=True)
    assert router.is_stalled() is True
    d3 = router.select_compute(phase="execute", complexity="high", consecutive_failures=3, budget=budget)
    assert d3.thinking_level == "xhigh"

    # Budget cap when <20% remaining
    budget.spent_usd = 8.5
    d4 = router.select_compute(phase="plan", complexity="high", budget=budget)
    assert d4.thinking_level == "medium"

    # Early exit when all checks pass
    d5 = router.select_compute(phase="execute", all_checks_passed=True, budget=budget)
    assert d5.should_early_exit is True
