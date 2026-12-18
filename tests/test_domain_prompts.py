"""Unit tests for PLE-Core discipline auto-detection & domain checklists."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ple_core.domain_prompts import (
    build_domain_guidance,
    detect_discipline,
    get_domain_checklist,
)
from ple_core.indexer import index_workspace


def test_detect_mechanical_from_prompt_and_manifest(tmp_path: Path) -> None:
    (tmp_path / "data_hall_mep.ifc").write_text("FILE_SCHEMA(('IFC4'));\n", encoding="utf-8")
    (tmp_path / "chilled_water_piping.dxf").write_text("0\nEOF\n", encoding="utf-8")
    manifest = index_workspace(tmp_path)

    guidance = build_domain_guidance(
        "Design clash-free MEP pipe routing through the data hall and verify pressure drop.",
        manifest=manifest,
    )
    assert guidance["discipline"] == "mechanical"
    assert "3D Clash & Clearance" in guidance["checklist"]
    assert "Q_dot" in guidance["checklist"]


def test_detect_electrical_from_div26_prompt() -> None:
    disc = detect_discipline(
        "Perform MV/LV cable sizing, NEC voltage drop check, and Division 26 device takeoff from panelboards."
    )
    assert disc == "electrical"
    checklist = get_domain_checklist(disc)
    assert "voltage drop" in checklist.lower()
    assert "ampacity" in checklist.lower()


def test_detect_structural_and_civil_and_general() -> None:
    assert detect_discipline("Compute ASCE 7 seismic base shear and moment frame DCR.") == "structural"
    assert detect_discipline("Evaluate stormwater drainage culvert using Manning's equation and grading cut/fill.") == "civil"
    assert detect_discipline("Summarize the attached project files.") == "general"
    assert "Dimensional Consistency" in get_domain_checklist("unknown_discipline")
