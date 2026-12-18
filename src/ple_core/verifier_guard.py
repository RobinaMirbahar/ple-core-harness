"""Deterministic dimensional-consistency and engineering verification guard.

Provides:
1. DimensionalGuard: unit compatibility & conversion backed by `pint` when
   installed, with a zero-dependency pure-Python SI/Imperial fallback.
2. Static AST script linter to flag unannotated unit conversions.
3. EngineeringVerifier: deliverable existence, physical bounds, and dual-path
   sanity cross-checks.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import pint  # type: ignore

    _HAS_PINT = True
except Exception:
    pint = None
    _HAS_PINT = False


# Pure-Python fallback table: unit -> (dimension_family, factor_to_si_base)
_FALLBACK_UNITS: dict[str, tuple[str, float]] = {
    # Length (base: m)
    "m": ("length", 1.0),
    "mm": ("length", 1e-3),
    "cm": ("length", 1e-2),
    "km": ("length", 1e3),
    "in": ("length", 0.0254),
    "ft": ("length", 0.3048),
    # Force (base: N)
    "n": ("force", 1.0),
    "kn": ("force", 1e3),
    "lbf": ("force", 4.4482216152605),
    "kip": ("force", 4448.2216152605),
    # Pressure / Stress (base: Pa)
    "pa": ("pressure", 1.0),
    "kpa": ("pressure", 1e3),
    "mpa": ("pressure", 1e6),
    "psi": ("pressure", 6894.757293168),
    "psf": ("pressure", 47.88025898033584),
    "ksi": ("pressure", 6894757.293168),
    # Power (base: W)
    "w": ("power", 1.0),
    "kw": ("power", 1e3),
    "mw": ("power", 1e6),
    "hp": ("power", 745.6998715822702),
    "btu/hr": ("power", 0.2930710701722222),
    # Energy (base: J)
    "j": ("energy", 1.0),
    "kj": ("energy", 1e3),
    "kwh": ("energy", 3.6e6),
    "btu": ("energy", 1055.05585262),
    # Mass (base: kg)
    "kg": ("mass", 1.0),
    "g": ("mass", 1e-3),
    "lb": ("mass", 0.45359237),
    "ton": ("mass", 907.18474),
    # Flow (base: m3/s)
    "m3/s": ("flow", 1.0),
    "cfm": ("flow", 0.0004719474432),
    "gpm": ("flow", 6.30901964e-5),
    # Electrical
    "v": ("voltage", 1.0),
    "kv": ("voltage", 1e3),
    "a": ("current", 1.0),
    "ma": ("current", 1e-3),
    "ohm": ("resistance", 1.0),
    "kva": ("apparent_power", 1e3),
    "va": ("apparent_power", 1.0),
}

_MAGIC_CONVERSION_FACTORS: frozenset[float] = frozenset(
    {0.3048, 3.28084, 25.4, 4.44822, 6894.76, 0.293071, 3.41214}
)


@dataclass
class CheckResult:
    """Outcome of a single deterministic verification check."""

    passed: bool
    check_name: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class VerificationReport:
    """Aggregated result of all verification checks."""

    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        lines = [f"VERIFICATION_REPORT: {status} ({len(self.checks)} checks)"]
        for c in self.checks:
            mark = "OK" if c.passed else "FAIL"
            lines.append(f"  [{mark}] {c.check_name}: {c.message}")
        return "\n".join(lines)


class DimensionalGuard:
    """Checks dimensional compatibility and converts engineering units."""

    def __init__(self, force_fallback: bool = False) -> None:
        self._use_pint = _HAS_PINT and not force_fallback
        self._ureg = pint.UnitRegistry() if self._use_pint else None

    @property
    def backend(self) -> str:
        return "pint" if self._use_pint else "pure_python"

    def check_unit_compatibility(self, unit_a: str, unit_b: str) -> CheckResult:
        if self._use_pint and self._ureg is not None:
            try:
                qa = self._ureg.Quantity(1.0, unit_a)
                qb = self._ureg.Quantity(1.0, unit_b)
                ok = qa.dimensionality == qb.dimensionality
                return CheckResult(
                    passed=ok,
                    check_name="unit_compatibility",
                    message=(
                        f"'{unit_a}' and '{unit_b}' are dimensionally compatible"
                        if ok
                        else f"Dimensional mismatch: '{unit_a}' ({qa.dimensionality}) "
                        f"vs '{unit_b}' ({qb.dimensionality})"
                    ),
                    details={"backend": "pint", "unit_a": unit_a, "unit_b": unit_b},
                )
            except Exception as exc:
                return CheckResult(
                    passed=False,
                    check_name="unit_compatibility",
                    message=f"Invalid unit expression: {exc}",
                    details={"backend": "pint"},
                )

        # Pure-Python fallback
        ka = unit_a.strip().lower()
        kb = unit_b.strip().lower()
        if ka not in _FALLBACK_UNITS or kb not in _FALLBACK_UNITS:
            return CheckResult(
                passed=False,
                check_name="unit_compatibility",
                message=f"Unknown unit in fallback table: '{unit_a}' or '{unit_b}'",
                details={"backend": "pure_python"},
            )
        fam_a, _ = _FALLBACK_UNITS[ka]
        fam_b, _ = _FALLBACK_UNITS[kb]
        ok = fam_a == fam_b
        return CheckResult(
            passed=ok,
            check_name="unit_compatibility",
            message=(
                f"'{unit_a}' and '{unit_b}' share dimension '{fam_a}'"
                if ok
                else f"Dimensional mismatch: '{unit_a}' ({fam_a}) vs '{unit_b}' ({fam_b})"
            ),
            details={"backend": "pure_python", "fam_a": fam_a, "fam_b": fam_b},
        )

    def convert_value(self, value: float, from_unit: str, to_unit: str) -> float:
        if self._use_pint and self._ureg is not None:
            q = self._ureg.Quantity(value, from_unit)
            return float(q.to(to_unit).magnitude)

        ka = from_unit.strip().lower()
        kb = to_unit.strip().lower()
        if ka not in _FALLBACK_UNITS or kb not in _FALLBACK_UNITS:
            raise ValueError(f"Unsupported unit conversion: {from_unit} -> {to_unit}")
        fam_a, fac_a = _FALLBACK_UNITS[ka]
        fam_b, fac_b = _FALLBACK_UNITS[kb]
        if fam_a != fam_b:
            raise ValueError(
                f"Cannot convert incompatible dimensions: {from_unit} ({fam_a}) -> {to_unit} ({fam_b})"
            )
        return value * (fac_a / fac_b)

    def lint_python_script(self, source_code: str) -> CheckResult:
        """AST linter checking for syntax validity and unguarded magic unit factors."""
        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            return CheckResult(
                passed=False,
                check_name="script_unit_lint",
                message=f"SyntaxError at line {exc.lineno}: {exc.msg}",
            )

        uses_pint = False
        magic_hits: list[float] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "pint":
                        uses_pint = True
            elif isinstance(node, ast.ImportFrom) and node.module == "pint":
                uses_pint = True
            elif isinstance(node, ast.Constant) and isinstance(node.value, float):
                for magic in _MAGIC_CONVERSION_FACTORS:
                    if math.isclose(abs(node.value), magic, rel_tol=1e-3):
                        magic_hits.append(node.value)

        if magic_hits and not uses_pint:
            return CheckResult(
                passed=False,
                check_name="script_unit_lint",
                message=(
                    f"Detected unguarded magic unit-conversion constants {magic_hits} "
                    "without `pint` dimensional tracking."
                ),
                details={"magic_hits": magic_hits, "uses_pint": uses_pint},
            )
        return CheckResult(
            passed=True,
            check_name="script_unit_lint",
            message="Script passed dimensional lint check.",
            details={"uses_pint": uses_pint},
        )


class EngineeringVerifier:
    """Deterministic engineering deliverable and numerical sanity verifier."""

    def __init__(self, dimensional_guard: DimensionalGuard | None = None) -> None:
        self.guard = dimensional_guard or DimensionalGuard()

    def check_deliverables(
        self, workspace_dir: str | Path, required_files: list[str]
    ) -> CheckResult:
        root = Path(workspace_dir)
        missing: list[str] = []
        empty: list[str] = []
        for rel in required_files:
            p = root / rel
            if not p.exists():
                missing.append(rel)
            elif p.is_file() and p.stat().st_size == 0:
                empty.append(rel)

        ok = not missing and not empty
        msg = (
            f"All {len(required_files)} deliverables present and non-empty."
            if ok
            else f"Missing={missing}, Empty={empty}"
        )
        return CheckResult(
            passed=ok,
            check_name="deliverables_present",
            message=msg,
            details={"missing": missing, "empty": empty},
        )

    def check_dual_path_tolerance(
        self,
        primary: float,
        reference: float,
        rel_tol: float = 0.20,
        label: str = "metric",
    ) -> CheckResult:
        if not (math.isfinite(primary) and math.isfinite(reference)):
            return CheckResult(
                passed=False,
                check_name=f"dual_path:{label}",
                message=f"Non-finite value detected (primary={primary}, reference={reference}).",
            )
        denom = max(abs(reference), 1e-12)
        rel_err = abs(primary - reference) / denom
        ok = rel_err <= rel_tol
        return CheckResult(
            passed=ok,
            check_name=f"dual_path:{label}",
            message=(
                f"{label}: primary={primary:.4g} vs ref={reference:.4g} "
                f"(rel_err={rel_err:.1%}, tol={rel_tol:.1%})"
            ),
            details={"rel_err": rel_err, "rel_tol": rel_tol},
        )

    def check_bounds(
        self,
        value: float,
        low: float | None = None,
        high: float | None = None,
        label: str = "value",
    ) -> CheckResult:
        if not math.isfinite(value):
            return CheckResult(
                passed=False,
                check_name=f"bounds:{label}",
                message=f"{label} is non-finite ({value}).",
            )
        ok = True
        if low is not None and value < low:
            ok = False
        if high is not None and value > high:
            ok = False
        return CheckResult(
            passed=ok,
            check_name=f"bounds:{label}",
            message=f"{label}={value} within [{low}, {high}]" if ok else f"{label}={value} outside [{low}, {high}]",
            details={"value": value, "low": low, "high": high},
        )
