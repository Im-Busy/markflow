# Markflow

A smart batch converter that analyzes PDFs and routes them to the optimal conversion tool from a suite of 6 open-source PDF-to-Markdown converters (4 deployable everywhere, 2 with hardware/platform requirements).

## Architecture

```
[PDF Input] → Scouter → Router → Executor → Validator → [Markdown Output]
                ↓          ↓         ↓           ↓
           [Analyze]  [Select]  [Convert]  [Quality Check]
```

### 4-Agent Pipeline
1. **Scouter** — Probes PDF text layer, classifies document type, assesses complexity
2. **Router** — Selects optimal tool based on PDF characteristics using evidence-based decision tree
3. **Executor** — Runs selected tool with timeout handling and post-processing
4. **Validator** — Quality-checks output: char retention, structure, readability — triggers fallback if needed

## Tool Suite

| Tool | Strength | Speed (pps) | Notes |
|------|----------|-------------|-------|
| **opendataloader-pdf** | Fastest text extraction | 6.73 | Works on all platforms (needs Java) |
| **MarkItDown** (Microsoft) | Office-generated PDFs | 30.38 | Works on all platforms |
| **Docling** (IBM Research) | Layout analysis, formulas | 3.44 | Works on all platforms |
| **Marker** | Table structure | 0.14 | Requires GPU for practical use |
| **MinerU** | Full OCR pipeline | 0.28 | Works on all platforms (slower on CPU) |
| **PaddleOCR** (Baidu) | OCR engine | 0.05 | Broken on Windows (PIR compiler bug); Linux/Mac only |

## Quick Start

```bash
# Check all tools are installed
uv run main.py tool-check

# Convert a single PDF
uv run main.py convert path/to/file.pdf

# Batch convert a directory
uv run main.py batch path/to/pdf/dir/

# Run benchmark on test suite
uv run main.py benchmark --suite test_pdfs/
```

## Slash Commands

| Command | Description |
|---------|------------|
| `/convert <pdf>` | Single PDF conversion with full pipeline |
| `/batch <dir>` | Batch convert all PDFs in directory |
| `/tool-check` | Verify tool availability (all 6 installable; 4 work on all platforms) |
| `/benchmark` | Run available tools against test suite, collect metrics |

## Directory Structure

```
src/agents/     — Scouter, Router, Executor, Validator
src/pipeline/   — Batch controller, orchestration
src/utils/      — Config, logging, metrics, Pydantic models
scripts/        — CLI scripts
config/         — Tool configs, thresholds, routing rules
outputs/        — Generated markdown files
logs/           — Processing logs
test_pdfs/      — Sample PDFs for benchmarking
tools_test/     — Cloned tool repos (gitignored)
```

## Requirements

- Python >= 3.13
- uv (package manager)
- pdftotext (poppler-utils)
- Java (for opendataloader-pdf)
