# Project Guidelines

## Python Environment

This project uses **uv** for Python package and environment management. Always use uv commands:

- `uv run <command>` — Run Python scripts/commands in the project environment
- `uv add <package>` — Add a package to the project
- `uv remove <package>` — Remove a package from the project
- `uv sync` — Sync the environment with the lock file
- `uv pip install <package>` — Install packages using uv's pip interface (if needed)

**NEVER** use `python`, `pip`, `python3`, or `pip3` directly. Always prefix commands with `uv`.

Examples:
- Instead of `python script.py`, use `uv run script.py`
- Instead of `pip install requests`, use `uv add requests`
- Instead of `pip install -r requirements.txt`, use `uv sync`

## Session Start Protocol — CRITICAL FOR ALL SESSIONS

**Every new AI session MUST start by reading these files in order:**

1. **`MEMORY.md`** (project root) — Persistent handover state: current objective, completed tasks, discovered issues, next session priorities.
2. **`progress_docs/plans/full.md`** — Master plan with phase status, pending tasks, dependencies (when created).
3. **`progress_docs/current.md`** — Session log with timestamps and detailed action history.

After reading state, consult `.kilo/project-loop.md` for the DEEPEN/BROADEN/PIVOT/CONCLUDE decision framework.

The agent updates `MEMORY.md` continuously during the session. At session end, the agent writes a detailed handover to `progress_docs/handovers/` and updates both `MEMORY.md` and `progress_docs/current.md`.

## Tool Inventory

The 6 PDF-to-Markdown tools are cloned under `tools_test/` (gitignored from this repo):

| Tool | Repo | License | Key Strength | Speed (pps) |
|------|------|---------|-------------|-------------|
| opendataloader-pdf | github.com/opendataloader-project/opendataloader-pdf | Apache 2.0 | Fastest text extraction | 6.73 |
| MarkItDown | github.com/microsoft/markitdown | MIT | Office-generated PDFs | 30.38 |
| Docling | github.com/docling-project/docling | MIT | Layout analysis, formulas | 3.44 |
| Marker | github.com/VikParuchuri/marker | GPL-3.0 | Table structure | 0.14 |
| MinerU | github.com/opendatalab/MinerU | MinerU OSS | Full OCR pipeline | 0.28 |
| PaddleOCR | github.com/PaddlePaddle/PaddleOCR | Apache 2.0 | OCR engine | 0.05 |

## Agent-Centric Workflows — Slash Commands

### Agent Catalog

| Agent | File | Purpose |
|-------|------|---------|
| **scouter** | `.kilo/agent/scouter.md` | Analyzes PDF metadata: text layer, doc type, complexity, image presence |
| **router** | `.kilo/agent/router.md` | Selects optimal conversion tool based on Scouter output + config |
| **executor** | `.kilo/agent/executor.md` | Runs the selected conversion tool with timeout and error handling |
| **validator** | `.kilo/agent/validator.md` | Quality-checks output: char retention, structure, readability, triggers fallback |

### Slash Commands

| Command | Agent Pipeline | Usage |
|---------|---------------|-------|
| `/convert` | scouter → router → executor → validator | Convert a single PDF to Markdown |
| `/batch` | batch controller (all 4 agents) | Batch convert all PDFs in a directory |
| `/tool-check` | executor (validate only) | Verify all 6 tools are installed and accessible |
| `/benchmark` | executor (all tools) | Run all 6 tools against test PDFs, collect metrics |

### When to Use Slash Commands vs Direct CLI

| Situation | Use |
|-----------|-----|
| Convert a single PDF with routing | `/convert path/to/file.pdf` |
| Batch process a directory | `/batch path/to/dir/` |
| Check tool availability | `/tool-check` |
| Run comparison benchmarks | `/benchmark --suite test_pdfs/` |
| Direct tool invocation (debug) | `uv run scripts/execute_tool.py --tool docling --input file.pdf` |
| Manual scouting only | `uv run scripts/scout_pdf.py --input file.pdf` |

## Target Directory Conventions

```
root/
├── src/               # Python source (agents, pipeline, utils)
│   ├── agents/        # Scouter, Router, Executor, Validator implementations
│   ├── pipeline/      # Batch controller, orchestration
│   └── utils/         # Shared utilities (config, logging, metrics)
├── tests/             # All tests
├── scripts/           # CLI scripts
├── docs/              # Documentation
├── config/            # Tool configs, thresholds, routing logic
├── outputs/           # Generated markdown outputs
├── logs/              # Processing logs
├── progress_docs/     # Progress tracking (plans, handovers, current.md)
│   ├── plans/
│   └── handovers/
├── tools_test/        # Cloned tool repos (gitignored)
├── test_pdfs/         # Sample PDFs for benchmarking
├── kilo.json          # Kilo agent config
├── AGENTS.md          # This file
├── MEMORY.md          # Session handover state
└── pyproject.toml     # Project metadata + dependencies
```

## Anti-Patterns

- `.py` files at root → belongs in `src/`, `tests/`, or `scripts/`
- `.md` files at root (except `AGENTS.md`, `README.md`, `MEMORY.md`) → belongs in `docs/`
- Duplicate directories (`output/` + `outputs/`)
- Direct pip/conda installs → always use `uv`
- Hardcoded tool paths → use config or discovery
- Running OCR on text-layer PDFs → wasteful and error-prone
