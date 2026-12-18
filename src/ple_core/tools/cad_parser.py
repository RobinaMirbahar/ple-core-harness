"""Deterministic CAD/DXF parser for PLE-Core.

Uses `ezdxf` when installed to extract layers, text/MTEXT annotations,
dimensions, block inserts/counts, entity counts, and bounding extents.
Falls back gracefully to a lightweight ASCII DXF text scanner if `ezdxf`
is unavailable.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any


def _fallback_parse_dxf(p: Path, max_entities: int) -> dict[str, Any]:
    """Lightweight pure-Python ASCII DXF parser fallback."""
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    entity_counts: Counter[str] = Counter()
    layers: set[str] = set()
    texts: list[str] = []

    i = 0
    n = len(lines)
    while i + 1 < n and sum(entity_counts.values()) < max_entities:
        code = lines[i].strip()
        val = lines[i + 1].strip()
        if code == "0" and val in {
            "LINE",
            "LWPOLYLINE",
            "POLYLINE",
            "CIRCLE",
            "ARC",
            "TEXT",
            "MTEXT",
            "INSERT",
            "DIMENSION",
        }:
            entity_counts[val] += 1
        elif code == "8" and val:
            layers.add(val)
        elif code == "1" and val and len(texts) < 100:
            texts.append(val)
        i += 2

    return {
        "ok": True,
        "backend": "ascii_fallback",
        "path": p.as_posix(),
        "layers": sorted(layers),
        "entity_counts": dict(entity_counts),
        "block_inserts": {},
        "texts": texts,
        "dimensions": [],
        "extents": None,
        "truncated": sum(entity_counts.values()) >= max_entities,
    }


def parse_dxf(path: str, max_entities: int = 500) -> dict[str, Any]:
    """Parse a DXF drawing into structured layers, text, dimensions, blocks, and extents."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"File not found: {path}", "path": path}

    try:
        import ezdxf  # type: ignore
    except ImportError:
        return _fallback_parse_dxf(p, max_entities=max_entities)

    try:
        doc = ezdxf.readfile(str(p))
    except Exception as exc:
        return {"ok": False, "backend": "ezdxf", "path": p.as_posix(), "error": str(exc)}

    msp = doc.modelspace()
    layers = sorted({layer.dxf.name for layer in doc.layers})
    entity_counts: Counter[str] = Counter()
    block_inserts: Counter[str] = Counter()
    texts: list[dict[str, Any]] = []
    dimensions: list[dict[str, Any]] = []

    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")

    def _update_extents(x: float, y: float) -> None:
        nonlocal min_x, min_y, max_x, max_y
        min_x = min(min_x, x)
        min_y = min(min_y, y)
        max_x = max(max_x, x)
        max_y = max(max_y, y)

    processed = 0
    truncated = False
    for ent in msp:
        if processed >= max_entities:
            truncated = True
            break
        processed += 1
        etype = ent.dxftype()
        entity_counts[etype] += 1

        if etype == "INSERT":
            block_inserts[getattr(ent.dxf, "name", "UNKNOWN")] += 1
            ins = getattr(ent.dxf, "insert", None)
            if ins is not None:
                _update_extents(float(ins.x), float(ins.y))
        elif etype in {"TEXT", "MTEXT"} and len(texts) < 150:
            raw_text = ent.plain_text() if etype == "MTEXT" else getattr(ent.dxf, "text", "")
            if raw_text:
                texts.append(
                    {
                        "type": etype,
                        "layer": getattr(ent.dxf, "layer", "0"),
                        "text": str(raw_text).strip(),
                    }
                )
        elif etype == "DIMENSION" and len(dimensions) < 150:
            dimensions.append(
                {
                    "layer": getattr(ent.dxf, "layer", "0"),
                    "text": getattr(ent.dxf, "text", ""),
                    "measurement": getattr(ent, "get_measurement", lambda: None)(),
                }
            )
        elif etype == "LINE":
            start = getattr(ent.dxf, "start", None)
            end = getattr(ent.dxf, "end", None)
            if start is not None:
                _update_extents(float(start.x), float(start.y))
            if end is not None:
                _update_extents(float(end.x), float(end.y))
        elif etype == "CIRCLE":
            c = getattr(ent.dxf, "center", None)
            r = float(getattr(ent.dxf, "radius", 0.0))
            if c is not None:
                _update_extents(float(c.x) - r, float(c.y) - r)
                _update_extents(float(c.x) + r, float(c.y) + r)

    extents = (
        {"min_x": min_x, "min_y": min_y, "max_x": max_x, "max_y": max_y}
        if min_x != float("inf")
        else None
    )

    return {
        "ok": True,
        "backend": "ezdxf",
        "path": p.as_posix(),
        "dxf_version": getattr(doc, "dxfversion", None),
        "layers": layers,
        "entity_counts": dict(entity_counts),
        "block_inserts": dict(block_inserts),
        "texts": texts,
        "dimensions": dimensions,
        "extents": extents,
        "truncated": truncated,
    }
