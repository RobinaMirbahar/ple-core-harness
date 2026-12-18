"""Targeted discipline auto-detection and high-signal engineering checklists.

Prioritizes Mechanical (41.1% of Stage 2) and Electrical (32.1% of Stage 2)
workflows while covering Structural, Civil, and General physical engineering
invariants to prevent safety-gate failures (G=0 cliff at 0.40).
"""

from __future__ import annotations

import re
from typing import Any, Literal

Discipline = Literal["mechanical", "electrical", "structural", "civil", "general"]

_DISCIPLINE_KEYWORDS: dict[str, tuple[tuple[str, int], ...]] = {
    "mechanical": (
        ("mep", 3),
        ("hvac", 3),
        ("chilled water", 3),
        ("cooling water", 3),
        ("heat rejection", 3),
        ("data hall", 2),
        ("duct", 2),
        ("piping", 2),
        ("pipe routing", 3),
        ("clash", 2),
        ("psychrometric", 3),
        ("ashrae", 3),
        ("cfm", 2),
        ("gpm", 2),
        ("btu", 2),
        ("pump", 2),
        ("chiller", 3),
        ("cooling tower", 3),
        ("thermal", 2),
        ("pressure drop", 2),
        ("flush plan", 2),
        ("hydronic", 3),
    ),
    "electrical": (
        ("division 26", 4),
        ("div 26", 3),
        ("nec", 3),
        ("nfpa 70", 3),
        ("ieee", 2),
        ("single-line", 3),
        ("one-line", 3),
        ("switchgear", 3),
        ("panelboard", 3),
        ("ampacity", 3),
        ("voltage drop", 3),
        ("breaker", 2),
        ("feeder", 2),
        ("mv/lv", 3),
        ("cable sizing", 3),
        ("short-circuit", 3),
        ("fault current", 3),
        ("kva", 2),
        ("transformer", 2),
        ("ups", 2),
        ("pdu", 3),
        ("conduit", 2),
        ("grounding", 2),
    ),
    "structural": (
        ("asce 7", 3),
        ("aci 318", 3),
        ("aisc", 3),
        ("seismic", 3),
        ("base shear", 3),
        ("moment frame", 3),
        ("shear wall", 3),
        ("roof deck", 2),
        ("beam", 2),
        ("column", 2),
        ("footing", 2),
        ("rebar", 3),
        ("lrfd", 3),
        ("asd", 2),
        ("deflection", 2),
        ("drift", 2),
        ("dcr", 2),
        ("kip", 2),
        ("bending moment", 3),
    ),
    "civil": (
        ("drainage", 3),
        ("stormwater", 3),
        ("grading", 3),
        ("cut/fill", 3),
        ("cut and fill", 3),
        ("manning", 3),
        ("culvert", 3),
        ("watershed", 3),
        ("runoff", 3),
        ("geotechnical", 2),
        ("geotech", 2),
        ("bearing capacity", 2),
        ("retaining wall", 2),
        ("slope stability", 3),
        ("pavement", 2),
        ("site model", 2),
        ("elevation", 1),
        ("invert", 2),
    ),
}

_DISCIPLINE_CHECKLISTS: dict[Discipline, str] = {
    "mechanical": (
        "DOMAIN_CHECKLIST [MECHANICAL / MEP]:\n"
        "- 3D Clash & Clearance: Verify hard/soft clearances (insulation, maintenance access, hanger space) "
        "and confirm a single consistent coordinate origin & units (ft vs mm) across all DXF/IFC layers.\n"
        "- Fluid & Pressure Drop: Enforce monotonic pressure drop along flow paths, check pipe/duct velocity "
        "limits, and verify pump NPSH_a > NPSH_r + safety margin.\n"
        "- Thermal & Energy Balance: Verify Q_dot = m_dot * c_p * delta_T, psychrometric bounds (0% <= RH <= 100%), "
        "and ASHRAE 90.1 / equipment part-load & lifecycle NPV discounting consistency.\n"
        "- Vector-First Verification: Extract routing geometry/coordinates programmatically (`parse_dxf`/`parse_ifc`) "
        "before inspecting visual crops; verify all unit conversions with `pint`."
    ),
    "electrical": (
        "DOMAIN_CHECKLIST [ELECTRICAL / DIVISION 26]:\n"
        "- NEC / IEEE Sizing: Verify voltage drop (<=3% branch, <=5% total), conductor ampacity after ambient "
        "temperature & conduit-fill derating, and overcurrent breaker/conductor coordination.\n"
        "- Topology & Continuity: Reconcile single-line / one-line diagram hierarchy (utility -> switchgear -> "
        "transformer -> UPS/PDU -> panelboards) with panel schedules and load totals (kW, kVA, PF).\n"
        "- Fault & Protection: Check AIC / SCCR ratings >= available fault current and verify grounding/bonding sizes.\n"
        "- Takeoff Reconciliation: Count devices/fixtures programmatically from CAD block inserts (`parse_dxf`) "
        "and cross-check against Division 26 spec overrides."
    ),
    "structural": (
        "DOMAIN_CHECKLIST [STRUCTURAL]:\n"
        "- Equilibrium & Load Path: Verify global static equilibrium (sum F = 0, sum M = 0) and continuous load "
        "path from roof/floor diaphragm to foundation.\n"
        "- Code & Combinations: Apply governing ASCE 7 / ACI 318 / AISC 360 load combinations (LRFD or ASD consistently; "
        "never mix factored and service loads).\n"
        "- Capacity & Serviceability: Confirm Demand-to-Capacity Ratio (DCR <= 1.0 or explicitly flag failures) "
        "and check deflection (L/240, L/360) and seismic story drift limits.\n"
        "- Unit Rigor: Guard kip vs lbf, psf vs psi vs ksi, and ft-kip vs in-lb with `pint`."
    ),
    "civil": (
        "DOMAIN_CHECKLIST [CIVIL / SITE]:\n"
        "- Continuity & Hydraulics: Verify mass/volume balance (inflow = outflow + storage; cut/fill balance) "
        "and Manning's / Rational Method velocity, Froude, and slope bounds.\n"
        "- Grading & Drainage: Confirm positive drainage slopes, invert elevation continuity (upstream > downstream), "
        "and cover depth over buried pipes/culverts.\n"
        "- Geotechnical Safety: Verify bearing capacity, sliding/overturning Factors of Safety, and groundwater/site "
        "class parameters cited directly from the geotech report."
    ),
    "general": (
        "DOMAIN_CHECKLIST [GENERAL PHYSICAL ENGINEERING]:\n"
        "- Dimensional Consistency: Use `pint` for all physical calculations; never hardcode unverified unit factors.\n"
        "- Evidence Grounding: Cite exact source file, page, section, or CAD layer for every input parameter.\n"
        "- Safety-Gate Audit: Ensure all required deliverables exist, Excel workbooks use live formulas without "
        "#REF!/#DIV/0!/#VALUE! errors, and no NaN/Inf values appear in outputs."
    ),
}


def _manifest_text(manifest: Any) -> str:
    """Extract searchable filename/category text from a WorkspaceManifest or dict."""
    if manifest is None:
        return ""
    if isinstance(manifest, str):
        return manifest
    if hasattr(manifest, "to_prompt_summary"):
        try:
            return str(manifest.to_prompt_summary(max_chars=4000))
        except Exception:
            pass
    if isinstance(manifest, dict):
        parts: list[str] = []
        for f in manifest.get("files", []):
            if isinstance(f, dict) and "rel_path" in f:
                parts.append(str(f["rel_path"]))
            else:
                parts.append(str(f))
        return " ".join(parts)
    return str(manifest)


def detect_discipline(task_prompt: str, manifest: Any = None) -> Discipline:
    """Auto-detect the primary engineering discipline from prompt + workspace manifest."""
    combined = f"{task_prompt}\n{_manifest_text(manifest)}".lower()
    scores: dict[str, int] = {d: 0 for d in _DISCIPLINE_KEYWORDS}

    for discipline, weighted_terms in _DISCIPLINE_KEYWORDS.items():
        for term, weight in weighted_terms:
            pattern = r"\b" + re.escape(term) + r"\b"
            if re.search(pattern, combined):
                scores[discipline] += weight

    best_disc = max(scores, key=lambda d: scores[d])
    if scores[best_disc] == 0:
        return "general"
    return best_disc  # type: ignore[return-value]


def get_domain_checklist(discipline: str) -> str:
    """Return the concise engineering checklist & physical invariants for a discipline."""
    key = discipline.strip().lower()
    if key in _DISCIPLINE_CHECKLISTS:
        return _DISCIPLINE_CHECKLISTS[key]  # type: ignore[index]
    return _DISCIPLINE_CHECKLISTS["general"]


def build_domain_guidance(task_prompt: str, manifest: Any = None) -> dict[str, str]:
    """Detect discipline and return both the detected label and compact checklist."""
    disc = detect_discipline(task_prompt, manifest=manifest)
    return {
        "discipline": disc,
        "checklist": get_domain_checklist(disc),
    }
