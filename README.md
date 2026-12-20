# PLE-Core (`ple-core-neon`)

[![Competition](https://img.shields.io/badge/Kaggle-PLE%20Agent%20Harness-20BEFF?logo=kaggle&logoColor=white)](https://www.kaggle.com/competitions/physical-engineerings-last-exam)
[![Leaderboard](https://img.shields.io/badge/Benchmark-ple--bench.com-4285F4)](https://ple-bench.com/)
[![Model](https://img.shields.io/badge/Single--Model-google--cloud%2Fgemini--4--neon-34A853)](submission.yaml)
[![Container](https://img.shields.io/badge/Stage%202%20Sandbox-egress%3A%20none-orange)](submission.yaml)
[![Tests](https://img.shields.io/badge/pytest-14%2F14%20passing-brightgreen)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Technical Report](https://img.shields.io/badge/Paper-PDF%20Technical%20Report-B31B1B)](docs/Robina_Mirbahar_PLE_Core_Paper.pdf)

**PLE-Core** is a Pareto-efficient, single-model engineering agent harness designed for **Physical-Engineering's Last Exam (PLE)** against the official `google-research/ple` WebSocket/Harbor evaluation contract (`taskbridge.py`).

Instead of relying on expensive multi-model ensembles (which are disallowed under Stage 2 single-model rules) or blind LLM retries, PLE-Core combines **Tier-0 deterministic engineering tooling**, **single-model `thinking_level` compute modulation**, **multimodal visual inspection**, and **pre-exit deterministic verification gates** to maximize rubric pass rates per dollar.

---

## Architecture Overview

```mermaid
flowchart LR
    A[Phase 0: Zero-LLM Indexer<br/>&lt;1s workspace manifest] --> B[Phase 1: Bounded Planner<br/>Discipline checklist + turn cap]
    B --> C[Phase 2: Code-First Worker<br/>Python + CAD/BIM/PDF + view_image<br/>+ VerifiedFactsLedger]
    C --> D[Phase 3: Independent Verifier<br/>Disk check + recomputation]
    D -->|Gaps found| C
    D -->|PASS| E[Container-Side Deliverable Gate<br/>Prevents 0.000 empty refusals]
    E -->|0 files written| C
    E -->|Files present| F[Deterministic Safety Audit<br/>Excel formulas, NaN/Inf, stubs]
    F --> G[Final Graded Deliverables]
```

### Core Engineering Innovations

![PLE-Core 4-Phase Pareto Architecture](docs/fig3_pareto_architecture.png)

1. **Phase 0 — Zero-LLM Workspace Indexer (`src/ple_core/indexer.py`):** Classifies CAD (`.dxf`), BIM (`.ifc`), PDFs, spreadsheets (`.xlsx`/`.csv`), RFIs, and scripts in `<1s` with zero token cost, emitting a prefix-stable manifest for prompt caching.
2. **Phase 1 — Bounded Discipline-Aware Planning (`src/ple_core/domain_prompts.py`, `src/ple_core/router.py`):** Auto-detects Mechanical, Electrical, Structural, or Civil tasks, injects domain-specific physical-invariant checklists, and caps planning turns (`MAX_TURNS_BY_PHASE = {"plan": 8, "execute": 100, "verify": 12, "fix": 20}`) to eliminate planner starvation.
3. **Phase 2 — Code-First Execution & Multimodal Inspection (`src/ple_core/tools/`, `serve.py`):**
   - Deterministic vector-first parsers: `parse_dxf`, `parse_ifc`, `parse_pdf`, `crop_pdf_roi`.
   - Multimodal `view_image(path)` tool paired with a binary-image guard on `read_file` (prevents raw PNG/JPG base64 decoding loops — **3.7× speedup**).
   - Persistent `VerifiedFactsLedger` (`record_verified_fact`) to prevent hallucinated intermediate numbers across long horizons.
   - 80%-turn deadline warning so the agent always finalizes deliverables before timeout.
4. **Phase 3 — Pre-Exit Deliverable & Safety Audit Gates (`serve.py`, `src/ple_core/safety_audit.py`):**
   - **Container-Side Deliverable Gate:** Snapshots workspace files before execution and blocks exit if zero new/modified deliverable files exist on disk, forcing a high-thinking `fix` round (eliminates `0.000` `empty` refusals on file-only graders).
   - **Deterministic Safety Audit:** Checks for unreplaced `"Submission stub"` placeholders, Excel formula errors (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`), `NaN`/`Inf` values, and dimensional consistency (`pint`).
5. **Single-Model Pareto Compute Modulation (`src/ple_core/model_adapter.py`, `src/ple_core/router.py`):** Dynamically scales `thinking_level` (`low` → `medium` → `high` → `xhigh`) on the single declared model (`google-cloud/gemini-4-neon`), with 6-step exponential-backoff retry on transient `429`/`5xx` gateway errors.

---

## Dev-Set Benchmark Results

Evaluated on the public `google/physical-engineerings-last-exam` dev set via Harbor `0.20.0` (local dev runs executed on `google-cloud/gemini-3.8-flash` with `JUDGE_MODEL=gemini-3.8-flash`; Stage 2 submission targets `google-cloud/gemini-4-neon`).

### Highlighted Non-Zero Dev Task Scores

![PLE-Core Verified Non-Zero Dev-Set Scores](docs/fig1_dev_scores_by_discipline.png)

| Task ID | Discipline | Score | Status | Runtime |
| :--- | :--- | :---: | :---: | :---: |
| `emergency-spillway-check` | Civil / Hydraulic | **0.324** | `ok` | 33.1 min |
| `fire-solve-convergence` | Mechanical / CFD | **0.279** | `ok` | 17.7 min |
| `seismic-diaphragm-shear` | Structural | **0.276** | `ok` | 23.6 min |
| `lv-cable-sizing` | Electrical | **0.206** | `ok` | 51.9 min |
| `roof-deck-design` | Structural | **0.195** | `ok` | 26.6 min |
| `data-hall-device-takeoff` | Electrical | **0.191** | `ok` | 24.9 min |
| `cooling-water-flush-plan` | Mechanical | **0.175** | `ok` | 87.8 min |
| `backfeed-energization-reply` | Electrical | **0.164** | `ok` | 24.5 min |
| `pre-application-capacity-response` | Electrical | **0.128** | `ok` | 13.3 min |
| `les-mesh-resolution` | Mechanical / CFD | **0.122** | `ok` | 16.7 min |
| `mv-conveyance-study` | Electrical | **0.113** | `ok` | 56.7 min |
| `solar-witness-test-package` | Electrical | **0.015** | `ok` | 63.4 min |

- **Post-Gate Pair 6 Mean Score:** **`0.196`** (+42% above the **`0.138`** Stage 2 qualification threshold, **2/2 `ok`**, zero `empty` refusals; Batch 3 mean **`0.1389`**), achieved even on `gemini-3.8-flash`.
- **Key Empirical Ablations:**

![PLE-Core Controlled Ablations](docs/fig2_ablation_impact.png)
  - **Container-Side Deliverable Gate:** Eliminated `empty` refusals on Pair 6 (**2/2 `ok`**, **`0.196`** mean, including `fire-solve-convergence` at **`0.279`**).
  - **Execution Turn Budget (`60 → 100`):** Lifted `cooling-water-flush-plan` from **`0.000` (`empty`) → `0.175` (`ok`)**.
  - **Multimodal `view_image(path)` + Binary `read_file` Guard:** Eliminated 90-turn raw-image read loops (**3.7× wall-clock speedup**).

---

## Repository Structure

```text
ple-core-harness/
├── submission.yaml              # Official Stage 2 contract (google-cloud/gemini-4-neon, egress: none)
├── Dockerfile                   # Offline-compatible harness container image
├── pyproject.toml               # Python 3.12+ dependencies (uv-managed)
├── serve.py                     # WebSocket harness entrypoint & 4-phase orchestrator
├── taskbridge.py                # Official PLEBench WebSocket task bridge
├── src/ple_core/
│   ├── model_adapter.py         # Single-model proxy client, thinking_level modulation & retry
│   ├── router.py                # Dynamic ComputeRouter (phase & stall-aware compute scaling)
│   ├── indexer.py               # Phase 0 zero-LLM workspace classifier & manifest builder
│   ├── domain_prompts.py        # Mechanical / Electrical / Structural / Civil checklists
│   ├── facts_ledger.py          # VerifiedFactsLedger for cross-turn numerical consistency
│   ├── safety_audit.py          # Pre-exit Excel, NaN/Inf & submission-stub audit gate
│   ├── verifier_guard.py        # Deterministic engineering & dimensional verification helpers
│   └── tools/                   # Deterministic CAD (DXF), BIM (IFC), and PDF/ROI parsers
├── tests/                       # 14 unit tests covering tools, router, ledger, and safety audit
└── artifacts/                   # Verified dev-set artifacts exported by Harbor
```

---

## Reproducible Ablation Controls

All architectural components default to `"1"` (enabled) and can be toggled to `"0"` for controlled ablation studies:

| Environment Variable | Default | Component Controlled |
| :--- | :---: | :--- |
| `PLE_USE_INDEXER` | `1` | Phase 0 zero-LLM workspace manifest |
| `PLE_USE_DOMAIN_TOOLS` | `1` | `parse_dxf`, `parse_ifc`, `parse_pdf`, `crop_pdf_roi` |
| `PLE_USE_LEDGER` | `1` | `VerifiedFactsLedger` (`record_verified_fact` + prompt injection) |
| `PLE_USE_SAFETY_AUDIT` | `1` | Pre-exit `run_safety_audit` repair gate |
| `PLE_COMPUTE_MODULATION` | `1` | Dynamic `ComputeRouter` vs. fixed `DEFAULT_THINKING_LEVEL` |

---

## Quickstart & Verification

```bash
# 1. Run local unit test suite (Windows or Linux — 14/14 passing)
uv run --with pytest pytest tests -v

# 2. Validate submission.yaml contract & container build (Linux + Docker)
cd ../ple-harness
uv run python -m kit check ../ple-core-harness --env-file .env

# 3. Run public dev set evaluation (Linux + Docker + Harbor 0.20.0)
uv run python eval/run.py ../ple-core-harness --env-file .env
```

## License

Released under the [MIT License](LICENSE).
