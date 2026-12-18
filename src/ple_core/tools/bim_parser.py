"""Deterministic BIM/IFC parser for PLE-Core.

Uses `ifcopenshell` when installed to extract IFC schema, building storeys,
spaces, element counts by IFC class, and key property sets. Falls back
gracefully to a lightweight STEP/IFC text parser when `ifcopenshell` is
not installed.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

_SCHEMA_RE = re.compile(r"FILE_SCHEMA\s*\(\s*\('([^']+)'\)", re.IGNORECASE)
_ENTITY_RE = re.compile(r"^#\d+\s*=\s*(IFC[A-Z0-9_]+)\s*\((.*)\)\s*;", re.IGNORECASE)
_QUOTED_STR_RE = re.compile(r"'([^']*)'")


def _fallback_parse_ifc(p: Path, max_elements: int) -> dict[str, Any]:
    """Lightweight STEP/IFC text parser fallback when ifcopenshell is absent."""
    schema = None
    element_counts: Counter[str] = Counter()
    storeys: list[str] = []
    spaces: list[str] = []
    property_sets: list[str] = []
    total_seen = 0
    truncated = False

    with p.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if schema is None:
                m_schema = _SCHEMA_RE.search(s)
                if m_schema:
                    schema = m_schema.group(1)
            m_ent = _ENTITY_RE.match(s)
            if not m_ent:
                continue
            if total_seen >= max_elements:
                truncated = True
                break
            total_seen += 1
            cls_name = m_ent.group(1).upper()
            args_str = m_ent.group(2)
            element_counts[cls_name] += 1

            strings = _QUOTED_STR_RE.findall(args_str)
            label = strings[1] if len(strings) > 1 else (strings[0] if strings else "")
            if cls_name == "IFCBUILDINGSTOREY" and label:
                storeys.append(label)
            elif cls_name == "IFCSPACE" and label:
                spaces.append(label)
            elif cls_name == "IFCPROPERTYSET" and label:
                property_sets.append(label)

    return {
        "ok": True,
        "backend": "step_text_fallback",
        "path": p.as_posix(),
        "schema": schema,
        "storeys": storeys[:50],
        "spaces": spaces[:100],
        "element_counts": dict(element_counts),
        "property_sets": property_sets[:100],
        "truncated": truncated,
    }


def parse_ifc(path: str, max_elements: int = 500) -> dict[str, Any]:
    """Parse an IFC BIM file into schema, storeys, spaces, element counts, and psets."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"File not found: {path}", "path": path}

    try:
        import ifcopenshell  # type: ignore
    except ImportError:
        return _fallback_parse_ifc(p, max_elements=max_elements)

    try:
        model = ifcopenshell.open(str(p))
    except Exception as exc:
        return {"ok": False, "backend": "ifcopenshell", "path": p.as_posix(), "error": str(exc)}

    storeys = [
        getattr(s, "Name", None) or getattr(s, "GlobalId", "Storey")
        for s in model.by_type("IfcBuildingStorey")[:50]
    ]
    spaces = [
        getattr(s, "Name", None) or getattr(s, "GlobalId", "Space")
        for s in model.by_type("IfcSpace")[:100]
    ]

    element_counts: Counter[str] = Counter()
    products = model.by_type("IfcProduct")
    truncated = len(products) > max_elements
    for prod in products[:max_elements]:
        element_counts[prod.is_a()] += 1

    psets = [
        getattr(ps, "Name", None) or "UnnamedPset"
        for ps in model.by_type("IfcPropertySet")[:100]
    ]

    return {
        "ok": True,
        "backend": "ifcopenshell",
        "path": p.as_posix(),
        "schema": getattr(model, "schema", None),
        "storeys": storeys,
        "spaces": spaces,
        "element_counts": dict(element_counts),
        "property_sets": psets,
        "truncated": truncated,
    }
