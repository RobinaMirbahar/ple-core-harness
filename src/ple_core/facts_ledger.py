"""Verified Facts Ledger for long-horizon PLE engineering trajectories.

Persists verified engineering quantities (with units and source citations),
design constraints, and open risks so critical boundary conditions and
coordinates never drift across context compaction over 6-hour runs.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class VerifiedFact:
    """A single verified engineering quantity or parameter."""

    key: str
    value: Any
    unit: str = ""
    source_file: str = ""
    citation: str = ""
    verified: bool = True


@dataclass
class VerifiedFactsLedger:
    """Structured ledger injected into compacted prompts to prevent numerical drift."""

    facts: dict[str, VerifiedFact] = field(default_factory=dict)
    constraints: list[str] = field(default_factory=list)
    open_risks: list[str] = field(default_factory=list)

    def record_fact(
        self,
        key: str,
        value: Any,
        unit: str = "",
        source_file: str = "",
        citation: str = "",
        verified: bool = True,
    ) -> dict[str, Any]:
        """Record or update a verified engineering fact."""
        fact = VerifiedFact(
            key=key,
            value=value,
            unit=unit,
            source_file=source_file,
            citation=citation,
            verified=verified,
        )
        self.facts[key] = fact
        return asdict(fact)

    def add_constraint(self, constraint: str) -> None:
        if constraint and constraint not in self.constraints:
            self.constraints.append(constraint)

    def add_risk(self, risk: str) -> None:
        if risk and risk not in self.open_risks:
            self.open_risks.append(risk)

    def to_dict(self) -> dict[str, Any]:
        return {
            "facts": {k: asdict(v) for k, v in self.facts.items()},
            "constraints": list(self.constraints),
            "open_risks": list(self.open_risks),
        }

    def save_json(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2, default=str), encoding="utf-8")

    @classmethod
    def load_json(cls, path: str | Path) -> "VerifiedFactsLedger":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        ledger = cls(
            constraints=list(data.get("constraints", [])),
            open_risks=list(data.get("open_risks", [])),
        )
        for k, v in data.get("facts", {}).items():
            ledger.facts[k] = VerifiedFact(**v)
        return ledger

    def to_compact_prompt(self, max_chars: int = 3000) -> str:
        """Render a concise, deterministic ledger block for post-compaction injection."""
        if not self.facts and not self.constraints and not self.open_risks:
            return "VERIFIED_FACTS_LEDGER: (empty)"

        lines: list[str] = ["VERIFIED_FACTS_LEDGER:"]
        if self.facts:
            lines.append("FACTS:")
            for k in sorted(self.facts):
                f = self.facts[k]
                tag = "VERIFIED" if f.verified else "UNVERIFIED"
                unit_str = f" {f.unit}" if f.unit else ""
                src_parts = [p for p in (f.source_file, f.citation) if p]
                src_str = f" [{' | '.join(src_parts)}]" if src_parts else ""
                lines.append(f"  - [{tag}] {f.key} = {f.value}{unit_str}{src_str}")

        if self.constraints:
            lines.append("CONSTRAINTS:")
            for c in self.constraints:
                lines.append(f"  - {c}")

        if self.open_risks:
            lines.append("OPEN_RISKS:")
            for r in self.open_risks:
                lines.append(f"  - {r}")

        text = "\n".join(lines)
        if len(text) > max_chars:
            return text[: max_chars - 28] + "\n... [ledger truncated]"
        return text
