# Command: /tool-check — Tool Availability Verification

## Purpose
Verify all PDF-to-Markdown tools are installed and accessible from the command line.

## Usage
```
/tool-check
/tool-check --tool docling  # Check specific tool only
/tool-check --json          # JSON output
```

## Checks Performed
For each tool, the Executor agent verifies:
1. Python package importable: `uv run python -c "import {package}"`
2. CLI binary on PATH (if applicable): `which {binary}`
3. Key dependencies present (e.g., Java for opendataloader-pdf)
4. Quick smoke test: run tool on a 1-page test PDF in `test_pdfs/`

## Output
```
TOOL CHECK REPORT — {timestamp}

opendataloader-pdf ..... ✓ (Python 1.2.0, Java 17.0.1)
MarkItDown ............. ✓ (0.1.5)
Docling ................ ✓ (2.93.0)
Marker ................. ✓ (1.10.2) ⚠ GPU required for practical use
MinerU ................. ✓ (3.1.0)
PaddleOCR .............. ✓ (3.x) ⚠ Broken on Windows (PIR compiler bug)

All tools installable. 4/6 fully deployable on all platforms.
```

If any tool fails:
```
Marker ................. ✗ ImportError: No module named 'marker'
                         → Fix: uv add marker-pdf
```

## Flags
- `--tool X`: Check only a specific tool
- `--json`: Output as JSON for programmatic consumption
- `--smoke-test`: Also run a quick conversion test on each tool
- `--verbose`: Show dependency versions and paths

## File Location
Integrated into `main.py` CLI
