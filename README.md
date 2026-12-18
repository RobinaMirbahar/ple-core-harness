# PLE-Core (`ple-core-neon`)

A Pareto-efficient, single-model agent harness for **Physical-Engineering's Last Exam (PLE)** built against the official `google-research/ple` WebSocket/Harbor contract.

## Architecture

`ple-core-neon` orchestrates a 4-phase engineering workflow over `taskbridge.py`:

1. **Phase 0 — Zero-LLM Workspace Indexer (`src/ple_core/indexer.py`):** Scans the task container in `<1s`, classifies CAD/DXF, BIM/IFC, PDFs, spreadsheets, RFIs, and scripts, and emits a prefix-stable manifest.
2. **Phase 1 — Bounded Planning (`src/ple_core/domain_prompts.py`, `src/ple_core/router.py`):** Auto-detects the primary discipline (Mechanical, Electrical, Structural, Civil) to inject physical-invariant checklists, and caps planning turns (`MAX_TURNS_BY_PHASE`) to prevent planner starvation.
3. **Phase 2 — Code-First Execution (`src/ple_core/tools/`, `src/ple_core/facts_ledger.py`):** Exposes deterministic vector-first parsers (`parse_dxf`, `parse_ifc`, `parse_pdf`, `crop_pdf_roi`), multimodal visual inspection (`view_image` with a binary `read_file` guard), a persistent `VerifiedFactsLedger` (`record_verified_fact`), and an 80%-turn deliverable deadline warning.
4. **Phase 3 — Deterministic Safety Audit & Verification (`src/ple_core/safety_audit.py`, `src/ple_core/verifier_guard.py`):** Runs a pre-exit `run_safety_audit` gate checking deliverable presence, unreplaced `"Submission stub"` placeholders, Excel live formulas / `#REF!`–`#DIV/0!` errors (`openpyxl`), `pint` dimensional consistency, and `NaN`/`Inf` outputs before independent LLM verification.

## Single-Model Contract (`submission.yaml`)

- **Model:** `google-cloud/gemini-4-neon` (single Google-sponsored model; no API keys committed).
- **Compute Modulation (`src/ple_core/model_adapter.py`, `src/ple_core/router.py`):** Dynamically modulates `thinking_level` (`low` / `medium` / `high` / `xhigh`) and `max_tokens` on the single declared model with silent fallback and 6-step exponential-backoff retry on transient `429`/`5xx` gateway errors.

## Ablation Environment Flags

All flags default to `"1"` (enabled) and can be toggled to `"0"` for controlled ablation studies:

| Variable | Controls |
|---|---|
| `PLE_USE_INDEXER` | Phase 0 zero-LLM workspace manifest |
| `PLE_USE_DOMAIN_TOOLS` | `parse_dxf`, `parse_ifc`, `parse_pdf`, `crop_pdf_roi` |
| `PLE_USE_LEDGER` | `VerifiedFactsLedger` (`record_verified_fact` + prompt injection) |
| `PLE_USE_SAFETY_AUDIT` | Automatic pre-exit `run_safety_audit` repair gate |
| `PLE_COMPUTE_MODULATION` | Dynamic `ComputeRouter` vs. fixed `DEFAULT_THINKING_LEVEL` |

## Local Verification & Submission Checks

```bash
# Run unit tests (Windows or Linux)
uv run --with pytest pytest tests -v

# Validate submission contract & container build (Linux + Docker)
cd ../ple-harness
uv run python -m kit check ../my-harness --env-file local.env

# Run public dev set (Linux + Docker + Harbor 0.20.0)
uv run python eval/run.py ../my-harness --env-file local.env
```
