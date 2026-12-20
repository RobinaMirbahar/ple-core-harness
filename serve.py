"""PLE-Core WebSocket harness entrypoint (`submission.yaml` -> `serve.py`).

Implements the PLEBench WebSocket serve protocol via `taskbridge.run(solve)`
and orchestrates:
  - Phase 0: Zero-LLM workspace indexing (`ple_core.indexer`)
  - Phase 1: Structured planning (`ple_core.router` thinking-level modulation)
  - Phase 2: Code-first execution with bash, file, and MCP tools
  - Phase 3: Deterministic engineering checks (`ple_core.verifier_guard`) +
             independent LLM verification & targeted fix rounds
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any

# Ensure `src/` is importable when invoked directly as `python serve.py`
_SRC_DIR = Path(__file__).resolve().parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import taskbridge  # noqa: E402
from ple_core.model_adapter import ModelAdapter  # noqa: E402

try:
    from ple_core import indexer as ple_indexer  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_indexer = None

try:
    from ple_core import router as ple_router  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_router = None

try:
    from ple_core import verifier_guard as ple_verifier  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_verifier = None

try:
    from ple_core import tools as ple_tools  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_tools = None

try:
    from ple_core import facts_ledger as ple_facts_ledger  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_facts_ledger = None

try:
    from ple_core import safety_audit as ple_safety_audit  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_safety_audit = None

try:
    from ple_core import domain_prompts as ple_domain_prompts  # noqa: E402
except ImportError:  # pragma: no cover - optional during staged bring-up
    ple_domain_prompts = None


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name, "1" if default else "0").strip().lower()
    return raw not in ("0", "false", "no", "off", "")


PLE_USE_INDEXER = _env_flag("PLE_USE_INDEXER", True)
PLE_USE_DOMAIN_TOOLS = _env_flag("PLE_USE_DOMAIN_TOOLS", True)
PLE_USE_LEDGER = _env_flag("PLE_USE_LEDGER", True)
PLE_USE_SAFETY_AUDIT = _env_flag("PLE_USE_SAFETY_AUDIT", True)
PLE_COMPUTE_MODULATION = _env_flag("PLE_COMPUTE_MODULATION", True)

RESULT_CHARS = 20_000
MAX_FIX_ROUNDS = 2
MAX_TURNS_BY_PHASE = {
    "plan": 8,
    "execute": 100,
    "verify": 12,
    "fix": 20,
}
MAX_TURNS_PER_PHASE = 40
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff")

PLANNER_PROMPT = (
    "You are a senior physical-engineering planner working in an offline Linux "
    "container (workdir: {workdir}). Inspect the workspace manifest and files "
    "without modifying any files. Produce a concise plan listing every required "
    "deliverable (exact path and format), governing codes/equations, data sources, "
    "and verification checks."
)

WORKER_PROMPT = (
    "You are an expert physical engineer working in an offline Linux container "
    "(workdir: {workdir}). Follow the plan, compute all numbers with Python scripts "
    "(never by hand), verify dimensional consistency, write every deliverable to its "
    "exact required path and format, and re-open each deliverable to confirm it. "
    "CRITICAL: Many graders DO NOT read your final chat message—they ONLY grade files "
    "created or modified inside {workdir}. Always save every required deliverable file "
    "on disk inside {workdir} and verify with `ls -la` that it exists and is non-empty "
    "before finishing. When complete, reply without tool calls summarizing each "
    "deliverable and key results."
)

VERIFIER_PROMPT = (
    "You are an independent engineering reviewer in an offline Linux container "
    "(workdir: {workdir}). Do not modify any files. First run `ls -la` or `find` in "
    "{workdir} to confirm every required deliverable file actually exists on disk and "
    "is non-empty—never reply PASS if a deliverable is missing or only in the chat "
    "summary. Inspect every deliverable against the task instructions and recompute "
    "key numbers. If all requirements hold, reply with the single word PASS. "
    "Otherwise list the exact numbered gaps to fix."
)


def _tool_spec(name: str, description: str, **params: str) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": v} for k, v in params.items()},
                "required": list(params.keys()),
            },
        },
    }


BASE_READ_ONLY_TOOLS = [
    _tool_spec("bash", "Run a read-only shell command in the task container.", command="string"),
    _tool_spec("read_file", "Read a text file from the task container.", path="string"),
    _tool_spec(
        "view_image",
        "Inspect an image file (.png/.jpg/.jpeg/.webp) from the task container visually.",
        path="string",
    ),
]

DOMAIN_READ_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "parse_dxf",
            "description": "Parse a DXF CAD drawing into structured JSON (layers, text/MTEXT, dimensions, blocks, extents).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "max_entities": {"type": "integer", "default": 500},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "parse_ifc",
            "description": "Parse an IFC BIM model into structured JSON (schema, storeys, spaces, element counts, properties).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "max_elements": {"type": "integer", "default": 500},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "parse_pdf",
            "description": "Extract vector text, tables, and page dimensions from a PDF document.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Optional 1-based or 0-based page indices to parse.",
                    },
                },
                "required": ["path"],
            },
        },
    },
]

LEDGER_TOOL = {
    "type": "function",
    "function": {
        "name": "record_verified_fact",
        "description": "Record a verified engineering quantity, unit, source file, and citation in the persistent facts ledger.",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "value": {"type": "string"},
                "unit": {"type": "string", "default": ""},
                "source_file": {"type": "string", "default": ""},
                "citation": {"type": "string", "default": ""},
                "verified": {"type": "boolean", "default": True},
            },
            "required": ["key", "value"],
        },
    },
}

SAFETY_AUDIT_TOOL = {
    "type": "function",
    "function": {
        "name": "run_safety_audit",
        "description": "Run deterministic pre-exit engineering safety audit (deliverables, Excel formulas/errors, Python unit linting, NaN/Inf checks).",
        "parameters": {
            "type": "object",
            "properties": {
                "workspace_dir": {"type": "string"},
                "required_files": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": [],
        },
    },
}

CROP_PDF_ROI_TOOL = {
    "type": "function",
    "function": {
        "name": "crop_pdf_roi",
        "description": "Render and crop a high-DPI region of interest (ROI) from a PDF page.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "page": {"type": "integer"},
                "bbox": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 4,
                    "maxItems": 4,
                    "description": "Bounding box [x0, y0, x1, y1] in PDF points.",
                },
                "dpi": {"type": "integer", "default": 200},
                "out_path": {"type": "string"},
            },
            "required": ["path", "page", "bbox"],
        },
    },
}

READ_ONLY_TOOLS = (
    BASE_READ_ONLY_TOOLS
    + (DOMAIN_READ_TOOLS if PLE_USE_DOMAIN_TOOLS else [])
    + ([SAFETY_AUDIT_TOOL] if PLE_USE_SAFETY_AUDIT else [])
)

WORKER_TOOLS = (
    READ_ONLY_TOOLS
    + [
        _tool_spec(
            "write_file",
            "Write UTF-8 text content to a file in the task container.",
            path="string",
            content="string",
        ),
    ]
    + ([CROP_PDF_ROI_TOOL] if PLE_USE_DOMAIN_TOOLS else [])
    + ([LEDGER_TOOL] if PLE_USE_LEDGER else [])
)


def _truncate(text: str, limit: int = RESULT_CHARS) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n... [truncated {len(text) - limit} chars] ...\n{text[-half:]}"


def _select_compute(
    router: Any,
    budget: Any,
    phase: str,
    retries: int = 0,
    forced_level: str | None = None,
) -> tuple[str, int | None, bool]:
    """Delegates thinking-level and max_tokens selection to `ComputeRouter`."""
    if forced_level is not None:
        return forced_level, None, False
    if not PLE_COMPUTE_MODULATION:
        fixed = os.environ.get("DEFAULT_THINKING_LEVEL", "medium").lower()
        return fixed, None, False
    if router is not None:
        decision = router.select_compute(
            phase=phase,
            consecutive_failures=retries,
            budget=budget,
        )
        return decision.thinking_level, decision.max_tokens, decision.should_early_exit
    defaults = {
        "plan": "medium",
        "execute": "high" if retries > 0 else "medium",
        "verify": "high",
        "fix": "xhigh" if retries >= 1 else "high",
    }
    return defaults.get(phase, "medium"), None, False


async def _run_tool(
    session: taskbridge.Session,
    name: str,
    arguments: dict[str, Any],
    mcp_clients: dict[str, Any],
    ledger: Any = None,
    pending_images: list[dict[str, Any]] | None = None,
) -> str:
    try:
        return await _dispatch_tool(
            session,
            name,
            arguments,
            mcp_clients,
            ledger=ledger,
            pending_images=pending_images,
        )
    except taskbridge.Cancelled:
        raise
    except Exception as exc:
        return f"Error ({type(exc).__name__}): {exc}"


async def _dispatch_tool(
    session: taskbridge.Session,
    name: str,
    arguments: dict[str, Any],
    mcp_clients: dict[str, Any],
    ledger: Any = None,
    pending_images: list[dict[str, Any]] | None = None,
) -> str:
    if name == "bash":
        res = await session.exec(str(arguments.get("command", "")))
        out = f"exit_code={res.get('exit_code')}\nstdout:\n{res.get('stdout', '')}\nstderr:\n{res.get('stderr', '')}"
        return _truncate(out)
    if name == "read_file":
        path = str(arguments.get("path", ""))
        if path.lower().endswith(IMAGE_EXTENSIONS):
            return (
                f"Error: '{path}' is a binary image. "
                f"Call view_image(path='{path}') instead of read_file."
            )
        data = await session.read_file(path)
        if isinstance(data, bytes):
            return _truncate(data.decode("utf-8", errors="replace"))
        return _truncate(str(data))
    if name == "view_image":
        path = str(arguments.get("path", ""))
        data = await session.read_file(path)
        raw = data if isinstance(data, bytes) else str(data).encode("utf-8")
        ext = Path(path).suffix.lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }
        mime = mime_map.get(ext, "image/png")
        b64 = base64.b64encode(raw).decode("ascii")
        if pending_images is not None:
            pending_images.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Visual inspection of {path}:"},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        },
                    ],
                }
            )
        return f"Loaded image {path} ({len(raw)} bytes, {mime}) for visual inspection."
    if name == "write_file":
        path = str(arguments.get("path", ""))
        content = str(arguments.get("content", ""))
        await session.write_file(path, content.encode("utf-8"))
        return f"Wrote {len(content)} chars to {path}"
    if name == "record_verified_fact":
        if ledger is None:
            return "Error: VerifiedFactsLedger is disabled or unavailable."
        try:
            ledger.record_fact(
                key=str(arguments["key"]),
                value=arguments["value"],
                unit=str(arguments.get("unit", "")),
                source_file=str(arguments.get("source_file", "")),
                citation=str(arguments.get("citation", "")),
                verified=bool(arguments.get("verified", True)),
            )
            return f"Recorded verified fact: {arguments['key']}"
        except Exception as exc:
            return f"Error recording fact: {exc}"
    if name == "run_safety_audit":
        if ple_safety_audit is None:
            return "Error: ple_core.safety_audit is not available."
        try:
            ws_dir = str(arguments.get("workspace_dir") or session.workdir)
            req = arguments.get("required_files")
            req_files = [str(f) for f in req] if isinstance(req, list) else None
            res = ple_safety_audit.run_safety_audit(ws_dir, required_files=req_files)
            return _truncate(json.dumps(res, default=str))
        except Exception as exc:
            return f"Error running safety audit: {exc}"
    if name in ("parse_dxf", "parse_ifc", "parse_pdf", "crop_pdf_roi"):
        if ple_tools is None:
            return f"Error: ple_core.tools is not available for {name}"
        fn = getattr(ple_tools, name, None)
        if not callable(fn):
            return f"Error: tool {name} not exported by ple_core.tools"
        try:
            if name == "parse_dxf":
                res = fn(
                    path=str(arguments["path"]),
                    max_entities=int(arguments.get("max_entities", 500)),
                )
            elif name == "parse_ifc":
                res = fn(
                    path=str(arguments["path"]),
                    max_elements=int(arguments.get("max_elements", 500)),
                )
            elif name == "parse_pdf":
                pages_arg = arguments.get("pages")
                pages = [int(p) for p in pages_arg] if isinstance(pages_arg, list) else None
                res = fn(path=str(arguments["path"]), pages=pages)
            else:  # crop_pdf_roi
                raw_bbox = arguments["bbox"]
                bbox = (
                    float(raw_bbox[0]),
                    float(raw_bbox[1]),
                    float(raw_bbox[2]),
                    float(raw_bbox[3]),
                )
                out_path = arguments.get("out_path")
                res = fn(
                    path=str(arguments["path"]),
                    page=int(arguments["page"]),
                    bbox=bbox,
                    dpi=int(arguments.get("dpi", 200)),
                    out_path=str(out_path) if out_path is not None else None,
                )
            return _truncate(json.dumps(res, default=str))
        except Exception as exc:
            return f"Error running {name}: {exc}"
    if name.startswith("mcp__"):
        _, server_name, tool_name = name.split("__", 2)
        client = mcp_clients.get(server_name)
        if client is None:
            return f"Error: unknown MCP server {server_name}"
        result = await client.call_tool(tool_name, arguments)
        return _truncate(json.dumps(result, default=str))
    return f"Error: unknown tool {name}"


async def _run_agent_loop(
    adapter: ModelAdapter,
    session: taskbridge.Session,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    mcp_clients: dict[str, Any],
    phase: str,
    router: Any = None,
    budget: Any = None,
    retries: int = 0,
    ledger: Any = None,
    forced_level: str | None = None,
) -> tuple[str, int]:
    total_tokens = 0
    max_turns = MAX_TURNS_BY_PHASE.get(phase, MAX_TURNS_PER_PHASE)
    deadline_step = int(max_turns * 0.8)
    for step in range(max_turns):
        if step == deadline_step:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "[DEADLINE WARNING] Fewer than 20% of turns remain in this phase. "
                        "Stop further exploration, write/replace all required output deliverables "
                        "now (no 'Submission stub' left behind), and call run_safety_audit."
                    ),
                }
            )
        level, max_tokens, early_exit = _select_compute(
            router=router,
            budget=budget,
            phase=phase,
            retries=retries,
            forced_level=forced_level,
        )
        if early_exit:
            return "Budget exhausted or early-exit triggered.", total_tokens

        resp = await adapter.complete(
            messages=messages,
            tools=tools,
            thinking_level=level,
            max_tokens=max_tokens,
        )
        total_tokens += resp.prompt_tokens + resp.completion_tokens
        messages.append(resp.raw_message)

        if router is not None and budget is not None:
            sig = resp.tool_calls[0]["function"]["name"] if resp.tool_calls else None
            router.record_step(budget=budget, tool_signature=sig, failed=False)

        if not resp.tool_calls:
            return resp.content, total_tokens

        pending_images: list[dict[str, Any]] = []
        for tc in resp.tool_calls:
            fn_name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            tool_out = await _run_tool(
                session,
                fn_name,
                args,
                mcp_clients,
                ledger=ledger,
                pending_images=pending_images,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": tool_out,
                }
            )
        if pending_images:
            messages.extend(pending_images)
    return "Reached maximum turns for phase.", total_tokens


async def _build_workspace_manifest(session: taskbridge.Session) -> str:
    """Phase 0 zero-LLM workspace manifest via container file listing."""
    res = await session.exec(
        "find . -maxdepth 4 -not -path '*/.*' -printf '%p\t%s\n' 2>/dev/null || find . -maxdepth 4 -not -path '*/.*'"
    )
    listing = str(res.get("stdout", "")).strip()
    if ple_indexer is not None:
        classify_fn = getattr(ple_indexer, "classify_listing", None)
        if callable(classify_fn):
            try:
                return str(classify_fn(listing))
            except Exception:
                pass
    return _truncate(listing, limit=8000)


async def _discover_mcp_tools(
    session: taskbridge.Session,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    clients: dict[str, Any] = {}
    tool_specs: list[dict[str, Any]] = []
    for srv in session.mcp_servers:
        srv_name = srv.get("name")
        if not srv_name:
            continue
        try:
            client = taskbridge.MCPClient(session, srv)
            await client.initialize()
            clients[srv_name] = client
            for t in await client.list_tools():
                t_name = t.get("name")
                if not t_name:
                    continue
                tool_specs.append(
                    {
                        "type": "function",
                        "function": {
                            "name": f"mcp__{srv_name}__{t_name}",
                            "description": t.get("description") or f"MCP tool {t_name}",
                            "parameters": t.get("inputSchema")
                            or {"type": "object", "properties": {}},
                        },
                    }
                )
        except Exception:
            continue
    return clients, tool_specs


async def solve(session: taskbridge.Session) -> str:
    """Main per-task coroutine invoked by `taskbridge.run(solve)`."""
    adapter = ModelAdapter()
    router = (
        ple_router.ComputeRouter()
        if (PLE_COMPUTE_MODULATION and ple_router is not None)
        else None
    )
    budget = (
        ple_router.ComputeBudget()
        if (PLE_COMPUTE_MODULATION and ple_router is not None)
        else None
    )
    ledger = (
        ple_facts_ledger.VerifiedFactsLedger()
        if (PLE_USE_LEDGER and ple_facts_ledger is not None)
        else None
    )
    mcp_clients, mcp_tools = await _discover_mcp_tools(session)
    all_worker_tools = WORKER_TOOLS + mcp_tools

    # Phase 0: Zero-LLM Workspace Indexer + Domain Guidance
    manifest = (
        await _build_workspace_manifest(session)
        if PLE_USE_INDEXER
        else "(Phase 0 indexer disabled via PLE_USE_INDEXER=0)"
    )
    domain_ctx = ""
    if ple_domain_prompts is not None:
        try:
            guidance = ple_domain_prompts.build_domain_guidance(session.instruction)
            checklist = guidance.get("checklist", "")
            if checklist:
                domain_ctx = f"\n\nDomain checklist ({guidance.get('discipline', 'general')}):\n{checklist}"
        except Exception:
            domain_ctx = ""

    # Snapshot initial workspace files inside the task container for the Deliverable Gate
    async def _snapshot_workdir() -> set[str]:
        try:
            res = await session.bash(
                f"find {session.workdir} -maxdepth 4 -type f -not -path '*/.*' -not -path '*/__pycache__/*' -printf '%P|%s|%T@\\n' 2>/dev/null | sort"
            )
            out = res.get("stdout", "") if isinstance(res, dict) else str(res)
            return {line.strip() for line in out.splitlines() if line.strip()}
        except Exception:
            return set()

    initial_snapshot = await _snapshot_workdir()

    # Phase 1: Planning
    plan_messages = [
        {"role": "system", "content": PLANNER_PROMPT.format(workdir=session.workdir) + domain_ctx},
        {
            "role": "user",
            "content": f"Task:\n{session.instruction}\n\nWorkspace manifest:\n{manifest}",
        },
    ]
    plan, _ = await _run_agent_loop(
        adapter,
        session,
        plan_messages,
        READ_ONLY_TOOLS,
        mcp_clients,
        phase="plan",
        router=router,
        budget=budget,
        ledger=ledger,
    )

    # Phase 2: Execution
    ledger_ctx = (
        f"\n\n{ledger.to_compact_prompt()}" if ledger is not None else ""
    )
    worker_messages = [
        {"role": "system", "content": WORKER_PROMPT.format(workdir=session.workdir) + domain_ctx},
        {
            "role": "user",
            "content": f"Task:\n{session.instruction}\n\nPlan:\n{plan}{ledger_ctx}",
        },
    ]
    summary, _ = await _run_agent_loop(
        adapter,
        session,
        worker_messages,
        all_worker_tools,
        mcp_clients,
        phase="execute",
        router=router,
        budget=budget,
        ledger=ledger,
    )

    # Phase 3: Verification & Fix Loop
    for fix_round in range(MAX_FIX_ROUNDS):
        ledger_ctx = (
            f"\n\n{ledger.to_compact_prompt()}" if ledger is not None else ""
        )
        verify_messages = [
            {
                "role": "system",
                "content": VERIFIER_PROMPT.format(workdir=session.workdir) + domain_ctx,
            },
            {
                "role": "user",
                "content": (
                    f"Task:\n{session.instruction}\n\nPlan:\n{plan}\n\n"
                    f"Engineer summary:\n{summary}{ledger_ctx}"
                ),
            },
        ]
        verdict, _ = await _run_agent_loop(
            adapter,
            session,
            verify_messages,
            READ_ONLY_TOOLS,
            mcp_clients,
            phase="verify",
            router=router,
            budget=budget,
            retries=fix_round,
            ledger=ledger,
        )
        if verdict.strip().upper() == "PASS":
            break
        worker_messages.append(
            {
                "role": "user",
                "content": f"Reviewer found gaps to fix:\n{verdict}\n\nFix all gaps and reply with your updated summary.",
            }
        )
        summary, _ = await _run_agent_loop(
            adapter,
            session,
            worker_messages,
            all_worker_tools,
            mcp_clients,
            phase="fix",
            router=router,
            budget=budget,
            retries=fix_round + 1,
            ledger=ledger,
        )

    # Pre-exit Container-Side Deliverable Gate (prevents 0.000 `empty` refusals)
    try:
        final_snapshot = await _snapshot_workdir()
        changed_or_new = final_snapshot - initial_snapshot
        if initial_snapshot and not changed_or_new:
            worker_messages.append(
                {
                    "role": "user",
                    "content": (
                        f"CRITICAL DELIVERABLE GATE FAILURE: Zero new or modified files were detected in {session.workdir}. "
                        "This task's grader will score 0.000 (`empty`) if no deliverable files are saved on disk—it does NOT grade your chat message alone. "
                        "Immediately create/save the required engineering deliverable file(s) in the exact path and format requested by the task prompt, "
                        "verify they exist and are non-empty with `ls -la`, and then reply with your summary."
                    ),
                }
            )
            summary, _ = await _run_agent_loop(
                adapter,
                session,
                worker_messages,
                all_worker_tools,
                mcp_clients,
                phase="fix",
                router=router,
                budget=budget,
                retries=MAX_FIX_ROUNDS,
                ledger=ledger,
                forced_level="high",
            )
    except Exception:
        pass

    # Pre-exit Deterministic Safety Audit Gate (protects against G=0 0.40 score cliff)
    if PLE_USE_SAFETY_AUDIT and ple_safety_audit is not None:
        try:
            audit = ple_safety_audit.run_safety_audit(session.workdir)
            critical = audit.get("critical_failures") or []
            if critical:
                worker_messages.append(
                    {
                        "role": "user",
                        "content": (
                            "CRITICAL PRE-EXIT SAFETY AUDIT FAILURES DETECTED:\n"
                            + "\n".join(f"- {c}" for c in critical)
                            + "\n\nRepair all critical failures immediately and reply with your updated summary."
                        ),
                    }
                )
                summary, _ = await _run_agent_loop(
                    adapter,
                    session,
                    worker_messages,
                    all_worker_tools,
                    mcp_clients,
                    phase="fix",
                    router=router,
                    budget=budget,
                    retries=MAX_FIX_ROUNDS,
                    ledger=ledger,
                    forced_level="high",
                )
        except Exception:
            pass

    return summary


if __name__ == "__main__":
    taskbridge.run(solve)
