# Project Rules: markflow

## PDF Processing Guardrails
- ALWAYS probe the PDF with `pdftotext` first before selecting a tool. Only 10 printable chars needed to detect text layer presence.
- NEVER use PaddleOCR on PDFs that already have a text layer — it introduces unnecessary OCR errors.
- NEVER use OCR-heavy tools (Marker, MinerU, PaddleOCR) on simple text-layer PDFs — orders of magnitude slower for no benefit.
- Normalize all markdown output to LF line endings. Add YAML frontmatter with source PDF + tool name + timestamp.
- Timeout per page: 60 seconds. If a tool exceeds this, kill the process and fall back.
- Marker is known to be Apple Silicon unfriendly (MPS backend bug forces CPU). Factor this into hardware-aware routing.
- PaddleOCR is non-functional on Windows due to a PaddlePaddle 3.3 PIR compiler bug. Works on Linux/Mac.

## Tool Decision Matrix (Evidence-Based)
Derived from the student comparison study across 5 PDF scenarios:

| PDF Type | Preferred Tool | Speed (pps) | Fallback |
|----------|---------------|-------------|----------|
| Text-layer, speed priority | opendataloader-pdf | 6.73 | MarkItDown |
| Text-layer, quality priority | Docling | 3.44 | Marker |
| Office-generated (Word→PDF) | MarkItDown | 30.38 | opendataloader-pdf |
| Academic dual-column | Docling | 3.44 | Marker |
| Table-heavy financial | Marker | 0.14 | Docling |
| Scanned, no text layer | MinerU | 0.28 | PaddleOCR |
| Presentation slides | MinerU | 0.28 | MarkItDown |
| General mixed content | Docling | 3.44 | MarkItDown |

## 6-Tool Architecture
The project wraps 6 open-source PDF-to-Markdown tools cloned under `tools_test/`:
1. **opendataloader-pdf** — Fastest text extraction (Python + Java JAR). Wins 4/5 scenario categories.
2. **MarkItDown** (Microsoft) — Blazing fast for Office-generated PDFs (30 pps). Lightweight.
3. **Docling** (IBM Research) — Most robust layout analysis. Best for academic/formula-heavy PDFs.
4. **Marker** — Best table structure preservation. Very slow on CPU (0.14 pps with GPU). GPL-3.0 license.
5. **MinerU** — Full OCR + layout pipeline. Good for scans. Heavy models.
6. **PaddleOCR** (Baidu) — OCR engine. Use as fallback only, never standalone for text-layer PDFs. **Non-functional on Windows** (PaddlePaddle PIR bug); works on Linux/Mac.

## Quality Gates
- Text retention ratio >= 0.7 for text-layer PDFs (vs pdftotext baseline).
- Text retention ratio >= 0.4 for scanned PDFs (OCR limitation).
- Structure score >= 2/5 (heading count, table markers, image references).
- No catastrophic word concatenation errors in output (>5% of words affected triggers retry).
- Auto-retry with fallback tool on failure (max 1 retry).

## Pipeline Agent Convention
- The 4-agent pipeline runs **Scouter → Router → Executor → Validator**.
- Each agent produces ASCII-safe JSON output to stdout (consumed by next agent).
- Agent failures are scoped — a Router failure does not kill the batch.
- All agent output includes `status` field: `SUCCESS | ERROR | TIMEOUT | SKIP`.

## Batch Processing Rules
- Pre-scan all PDFs with Scouter in parallel (max concurrency: 4).
- Group PDFs by selected tool before execution to minimize tool-switching overhead.
- Process tool clusters sequentially; within each cluster, max concurrency per tool: 2.
- Memory-intensive tools (Marker, MinerU, PaddleOCR) get concurrency=1.
- Generate batch summary report after completion.
