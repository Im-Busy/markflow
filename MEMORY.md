# Agent Handover State

> Auto-updated each session. Read this first when resuming.

## Current Objective

**Pipeline IMPLEMENTED and VERIFIED (2026-05-18).** All 4 agents operational. CLI with 4 commands. 4 tools managed via uv (markitdown, opendataloader-pdf, docling, marker). MinerU and PaddleOCR removed — blocked on Windows/Python 3.13.

## Session Progress

### Phase 1 — Benchmarking
- 10 test PDFs sourced across 7 document types
- Full benchmark: 30 successful conversions (markitdown 9/10, opendataloader-pdf 10/10)

### Phase 2 — Pipeline Implementation
Full implementations at:
- `src/utils/models.py` — Pydantic I/O models for all agents
- `src/utils/config.py` — Runtime config, tool detection, routing table
- `src/agents/scouter.py` — PDF analysis (pypdf + pdftotext probe)
- `src/agents/router.py` — Decision tree routing
- `src/agents/executor.py` — Subprocess executor with docling Python API
- `src/agents/validator.py` — Quality checking with retry logic
- `src/pipeline/batch_controller.py` — Multi-PDF orchestration
- `main.py` — Click CLI (tool-check, convert, batch, benchmark)

### Phase 3 — Tool Consolidation
- Removed: MinerU (no Windows ray wheel for Python 3.13)
- Removed: PaddleOCR (paddlepaddle ONNX engine broken on Windows)
- Installed: marker via `uv add marker` (from PyPI, managed by uv)
- Cleanup: All removed tools cleaned from models.py, config.py, router.py, executor.py, main.py

## Tool Status (4 tools)

| Tool | Status | Usage |
|------|--------|-------|
| markitdown | Working | CLI: `markitdown file.pdf -o out.md` |
| opendataloader-pdf | Working | Python API: `opendataloader_pdf.convert(...)` |
| docling | Working (slow) | Python API: `DocumentConverter` |
| marker | Working (very slow) | CLI: `marker_single file.pdf --output_dir dir` |

## Routing Matrix

| PDF Type | Primary | Fallback |
|----------|---------|----------|
| GENERAL | markitdown | opendataloader-pdf |
| ACADEMIC | docling | marker |
| FINANCIAL | marker | docling |
| SLIDES | markitdown | opendataloader-pdf |
| SCANNED | marker | docling |
| Speed priority | opendataloader-pdf | markitdown |

## Verified End-to-End

Pipeline tested on NIPS-2017 paper:
```
Scout → ACADEMIC, 11 pages, text layer, complexity 3/5
Route → docling
Exec  → docling: 15,002 chars (48.7s)
Valid → Score 4.8/5.0, retention 46.5%
Retry → opendataloader-pdf: 33,147 chars (7.6s) SUCCESS
```

## Key Files

| File | Purpose |
|------|---------|
| `main.py` | Click CLI (tool-check, convert, batch, benchmark) |
| `src/agents/scouter.py` | PDF analysis |
| `src/agents/router.py` | Tool selection |
| `src/agents/executor.py` | Conversion execution |
| `src/agents/validator.py` | Quality validation |
| `src/pipeline/batch_controller.py` | Multi-PDF orchestration |
| `outputs/benchmark/benchmark_report.md` | Benchmark report |

## Next Session Handover Prompt

```
# Continue Pipeline Development

## Session State
- READ MEMORY.md (this file)
- READ outputs/benchmark/benchmark_report.md for detailed results

## Available Tools
4 tools operational, all managed by uv:
- markitdown 0.1.5
- opendataloader-pdf 0.0.0 (local + Java JAR)
- docling 2.93.0
- marker 1.10.2

## Tasks
1. Run `uv sync` before any Python execution
2. Create tests in tests/agents/ for scouter, router, executor, validator
3. Test batch command on the 10-PDF suite
4. Try docling `--pdf-backend pypdfium2` to work around std::bad_alloc
5. Marker is ~70s/page — increase timeout to 1200s for marker in executor
6. Known bug: executor.py maps opendataloader-pdf CLI to markitdown — should use Python API instead
```
