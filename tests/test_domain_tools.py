"""Unit tests for PLE-Core deterministic domain parsers (DXF, IFC, PDF)."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ple_core.tools import crop_pdf_roi, parse_dxf, parse_ifc, parse_pdf


def test_parse_dxf_synthetic(tmp_path: Path) -> None:
    dxf_path = tmp_path / "plan.dxf"
    try:
        import ezdxf  # type: ignore

        doc = ezdxf.new("R2010")
        doc.layers.add("E-POWER")
        msp = doc.modelspace()
        msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "E-POWER"})
        msp.add_text("PANEL MDP-1", dxfattribs={"layer": "E-POWER"}).set_placement((2, 2))
        doc.saveas(str(dxf_path))
    except ImportError:
        dxf_path.write_text(
            "0\nSECTION\n2\nENTITIES\n0\nLINE\n8\nE-POWER\n0\nTEXT\n8\nE-POWER\n1\nPANEL MDP-1\n0\nENDSEC\n0\nEOF\n",
            encoding="utf-8",
        )

    res = parse_dxf(str(dxf_path))
    assert res["ok"] is True
    assert "E-POWER" in res["layers"]
    assert res["entity_counts"].get("LINE", 0) >= 1
    assert res["entity_counts"].get("TEXT", 0) >= 1


def test_parse_ifc_synthetic(tmp_path: Path) -> None:
    ifc_path = tmp_path / "building.ifc"
    ifc_path.write_text(
        "ISO-10303-21;\n"
        "HEADER;\n"
        "FILE_SCHEMA(('IFC4'));\n"
        "ENDSEC;\n"
        "DATA;\n"
        "#10=IFCBUILDINGSTOREY('g1',$,'Level 01',$,$,$,$,$,.ELEMENT.,0.0);\n"
        "#11=IFCSPACE('g2',$,'Data Hall A',$,$,$,$,$,.ELEMENT.,.INTERNAL.,$);\n"
        "#12=IFCWALL('g3',$,'Wall-1',$,$,$,$,$);\n"
        "#13=IFCPROPERTYSET('g4',$,'Pset_WallCommon',$,());\n"
        "ENDSEC;\n"
        "END-ISO-10303-21;\n",
        encoding="utf-8",
    )

    res = parse_ifc(str(ifc_path))
    assert res["ok"] is True
    assert res["schema"] == "IFC4"
    assert "Level 01" in res["storeys"]
    assert "Data Hall A" in res["spaces"]
    assert any("WALL" in k.upper() for k in res["element_counts"])


def test_parse_pdf_and_crop_roi_synthetic(tmp_path: Path) -> None:
    pdf_path = tmp_path / "spec.pdf"
    has_fitz = False
    try:
        import fitz  # type: ignore

        has_fitz = True
        doc = fitz.open()
        page = doc.new_page(width=400, height=300)
        page.insert_text((50, 100), "Division 26 - Electrical Specifications")
        doc.save(str(pdf_path))
        doc.close()
    except ImportError:
        pdf_path.write_bytes(b"%PDF-1.4\n%minimal placeholder\n%%EOF\n")

    res = parse_pdf(str(pdf_path), pages=[1])
    assert res["ok"] is True
    if has_fitz:
        assert res["total_pages"] == 1
        assert "Division 26" in res["pages"][0]["text"]

        roi = crop_pdf_roi(str(pdf_path), page=1, bbox=(0, 0, 200, 150), dpi=150)
        assert roi["ok"] is True
        assert Path(roi["out_path"]).exists()
        assert roi["width_px"] > 0 and roi["height_px"] > 0
    else:
        assert res["backend"] in {"pdfplumber", "fallback_metadata_only"}
