# Command: /benchmark — Multi-Tool Comparison

## Purpose
Run available PDF-to-Markdown tools against a test PDF suite and collect comparative metrics.

## Usage
```
/benchmark --suite test_pdfs/
/benchmark --suite test_pdfs/ --tool docling --tool marker
/benchmark --suite test_pdfs/ --repeat 3  # Run each tool 3 times
```

## Test Suite
The `test_pdfs/` directory should contain representative PDFs for each of the 5 scenarios:
1. **Dual-column academic paper** (e.g., arXiv paper with formulas)
2. **Financial report** (e.g., annual report with tables)
3. **Scanned document** (e.g., photocopy with no text layer)
4. **Presentation slides** (e.g., lecture deck)
5. **Long-form text + images** (e.g., report/article)

## Execution
For each PDF in the suite:
1. Run Scouter to determine PDF type and characteristics
2. Run ALL tools (not just the Router-selected one) — excludes PaddleOCR on Windows, Marker on CPU-only systems
3. Run Validator on each output
4. Collect: char count, char retention, structure score, processing time, PPS

## Output

### Per-PDF Comparison Table
```
benchmark: attention_is_all_you_need.pdf (ACADEMIC, 8 pages, text layer)

| Tool       | Time (s) | PPS  | Chars  | Retention | Structure | Score |
|------------|----------|------|--------|-----------|-----------|-------|
| opendataloader-pdf | 1.2 | 6.73 | 12450 | 0.89 | 3 | 4.1 |
| MarkItDown  | 0.3 | 30.4 | 12800 | 0.91 | 4 | 4.3 |
| Docling     | 2.3 | 3.48 | 13100 | 0.94 | 5 | 4.6 |
| Marker      | 57.1 | 0.14 | 12500 | 0.89 | 5 | 4.2 |
| MinerU      | 28.6 | 0.28 | 11800 | 0.84 | 4 | 3.8 |
| PaddleOCR   | 160.0| 0.05 | 6500  | 0.46 | 2 | 2.1 |

Best tool: Docling (score 4.6, time 2.3s)
Router pick: Docling ✓
```

### Aggregate Summary
```
BENCHMARK SUMMARY — {timestamp}
Suite: 5 PDFs × 4-6 tools (depending on platform) = ~25 conversions

Overall Rankings (avg quality score):
1. Docling ........... 4.2
2. MarkItDown ........ 3.9
3. opendataloader-pdf  3.7
4. Marker ............ 3.5
5. MinerU ............ 3.3
6. PaddleOCR ......... 2.1

Speed Rankings (avg PPS):
1. MarkItDown ........ 30.38
2. opendataloader-pdf  6.73
3. Docling ........... 3.44
4. MinerU ............ 0.28
5. Marker ............ 0.14
6. PaddleOCR ......... 0.05

Router Accuracy: {X}/{N} ({Y}%) — Router pick matched best tool
Total time: {Z}s
```

## Flags
- `--suite PATH`: Path to test PDF directory (required)
- `--tool X`: Only run specific tools (repeatable)
- `--repeat N`: Run each conversion N times and average metrics
- `--output PATH`: Save benchmark report to file
- `--csv`: Export results as CSV
- `--no-scout`: Skip Scouter, run all tools on all PDFs directly

## File Location
`scripts/benchmark.py` (or integrated into `main.py` CLI)
