# Markflow

A PDF-to-Markdown converter for single files and batches. Markflow analyzes
document type and complexity, chooses among six converter adapters, and
reports character retention and Markdown structure.

## Quick Start

Requires Python 3.13+, uv, Poppler's `pdftotext`, and the converter setup below.
Run from a source checkout:

```bash
uv sync --locked
uv run main.py --help

# Inspect converter discovery
uv run main.py tool-check

# Use your own PDF and a fresh output directory
uv run main.py convert path/to/file.pdf --tool markitdown --output-dir outputs/review-1

# Batch the directory's immediate *.pdf children
uv run main.py batch path/to/pdf/dir/

# Benchmark an explicit tool against your own PDF directory
uv run main.py benchmark --suite path/to/pdf/dir/ --tool markitdown --repeat 1
```

Use your own PDFs; no sample corpus ships with the checkout. Repeat `--tool`
to select several benchmark converters. Without it, benchmark attempts all six.

## Converters

| Converter / `--tool` value | Invocation | Setup |
|---|---|---|
| `opendataloader-pdf` | Python API | Install separately; requires Java. |
| MarkItDown (Microsoft), `markitdown` | `markitdown` CLI | Declared dependency. |
| Docling (IBM Research), `docling` | `DocumentConverter` API | Declared dependency; prepare its models/backend. |
| `marker` | `marker_single` CLI | Declared dependency; check hardware requirements. |
| `mineru` | `mineru` CLI | Install separately; the dependency file notes a Pillow conflict with Marker. |
| PaddleOCR (Baidu), `paddleocr` | `PaddleOCR.predict` API | Declared dependencies; prepare OCR models/backend. |

Check each converter's requirements and license. `tool-check` reports import
and CLI discovery; try a small PDF to check actual conversion.

## Pipeline

[Scouter](src/agents/scouter.py) probes the first page's text and document
metadata. [Router](src/agents/router.py) selects Docling for academic and
complex general documents, Marker for financial documents, MinerU for scans
and slides, and MarkItDown for simple general documents. It also selects a
fallback. Use `convert --tool` to choose a converter yourself.

[Executor](src/agents/executor.py) writes Markdown with source/tool/date
frontmatter. [Validator](src/agents/validator.py) reports retention, structure,
readability issues, and an `ACCEPT`, `RETRY`, or `MANUAL_REVIEW` action. Its
fixed gates require retention of 0.70 for text-layer PDFs or 0.40 otherwise,
plus structure of at least 2/5. These checks are heuristics; review the output.

The checkout entry point is [main.py](main.py). Python callers can use
[BatchController](src/pipeline/batch_controller.py) and the classes under
`src.agents`; no installed `markflow` command is declared. The files under
`.kilo/command/` are legacy prompt templates, not supported CLI entry points.

## Limits

- Routing does not check converter readiness. `tool-check` looks for `marker`
  while execution uses `marker_single`; missing tools do not cause a failing
  discovery exit code. Historical platform/speed notes are not readiness tests.
- Retention includes frontmatter and can be misleading with empty baselines.
  Missing output can bypass fallback; single-file retries are not revalidated,
  and batch success can survive quality failure. Inspect validation and files.
- Outputs can overwrite `<source-stem>_<tool>.md`; batch uses `outputs/`.
  API converters have no enforced timeout; no memory cap or process-tree
  cleanup is implemented. `--strict` is inactive.
- JSON config affects timeouts/scheduling; Validator/Router ignore its quality/
  routing fields. Configured CLI paths affect discovery only. Only MinerU
  consumes converter parameters (`lang`, `skip_formulas`, `skip_tables`, `method`).
- Benchmark includes quality-rejected executions and omits failed attempts from
  aggregates. `TOOL_PPS` contains historical estimates; executor speed uses
  estimated pages. Legacy helper scripts may run at import or infer successes
  from old files. Public `tests/` contains scaffolding only.
