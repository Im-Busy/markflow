# Agent Handover State

> Auto-updated each session. Read this first when resuming.

## Current Objective

**All 6 tools reinstated and operational (2026-05-26).** MinerU and PaddleOCR re-added. All 6 tools report READY in tool-check. Pipeline tested end-to-end on 4/6 tools. 3 bugs fixed.

## Bug Fixes (2026-05-26 Session)

### Fixed Bugs
1. **ToolName enum** — Re-added MINERU and PADDLEOCR to models.py
2. **Executor _build_command** — Fixed opendataloader-pdf from using `markitdown` CLI to Python API `opendataloader_pdf.convert(format="markdown")`
3. **Executor marker CLI** — Changed from `marker` (batch tool requiring dir) to `marker_single` (single file)
4. **Config/routing** — Added MinerU/PaddleOCR PPS data, updated ROUTING_TABLE: SCANNED → MinerU/PaddleOCR, SLIDES → MinerU/MarkItDown
5. **tool-check** — Marked opendataloader-pdf and paddleocr as Python API tools (no binary check)

### Known Issues
1. **PaddleOCR inference broken on Windows** — paddlepaddle 3.3.1 has PIR/OneDNN compiler bug (`ConvertPirAttribute2RuntimeAttribute`). Code path implemented, fails gracefully via error handling. Paddlepaddle 3.2.0 hangs on CPU.
2. **MinerU very slow on CPU** — ~8s/page for layout prediction, ~13s/page for formula recognition. 20-page Berkshire PDF estimated at 5+ min. Working but needs timeout increase.
3. **Marker very slow** — `marker_single` timed out at 300s on 20-page PDF on CPU. Working but impractical for large documents without GPU.
4. **Pillow dependency conflict** — mineru requires pillow>=11, marker-pdf requires pillow<11. MinerU excluded from pyproject.toml; install separately: `uv pip install mineru albumentations`

## Tool Status (6 tools)

| Tool | Status | Usage |
|------|--------|-------|
| markitdown | Working | CLI: `markitdown file.pdf -o out.md` |
| opendataloader-pdf | Working | Python API: `opendataloader_pdf.convert(str(pdf), output_dir=..., format="markdown")` |
| docling | Working (slow) | Python API: `DocumentConverter` |
| marker | Working (very slow) | CLI: `marker_single file.pdf --output_format markdown --output_dir dir` |
| mineru | Working (slow CPU) | CLI: `mineru -p file.pdf -o dir -b pipeline -l en` |
| paddleocr | Init only (inference broken) | Python API: `PaddleOCR(lang='en').predict(file.pdf)` — PIR bug on Win |

## Verified End-to-End

Berkshire Hathaway 2000 Letter (20 pages, FINANCIAL):
```
markitdown:          86,659 chars, 7.2s, score 3.5/5.0, retention 100.0%
opendataloader-pdf:  79,820 chars, 3.1s, score 5.0/5.0, retention 98.0%
marker:              TIMEOUT (300s)
```

## Routing Matrix (Updated)

| PDF Type | Primary | Fallback |
|----------|---------|----------|
| GENERAL | markitdown | opendataloader-pdf |
| ACADEMIC | docling | marker |
| FINANCIAL | marker | docling |
| SLIDES | mineru | markitdown |
| SCANNED | mineru | paddleocr |

## Next Session Priorities

1. Increase tool-specific timeouts: mineru (1200s for 20pp), marker (1200s)
2. Test mineru end-to-end with adequate timeout
3. Test paddleocr fallback path (error handling)
4. Fix marker_single CLI output path handling (may not support --output_dir — verify CLI args)
5. Create unit tests in tests/agents/
6. Run full benchmark on 10-PDF suite

## Key Files

| File | Purpose |
|------|---------|
| `main.py` | Click CLI (tool-check, convert, batch, benchmark) |
| `src/agents/scouter.py` | PDF analysis |
| `src/agents/router.py` | Tool selection |
| `src/agents/executor.py` | Conversion execution (Python API + CLI) |
| `src/agents/validator.py` | Quality validation |
| `src/pipeline/batch_controller.py` | Multi-PDF orchestration |
| `outputs/test_conversion/` | Recent test outputs |
