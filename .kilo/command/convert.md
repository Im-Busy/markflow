# Command: /convert — Single PDF Conversion

## Purpose
Convert a single PDF to Markdown using the full agent pipeline (Scouter → Router → Executor → Validator).

## Usage
```
/convert path/to/file.pdf
/convert path/to/file.pdf --strict  # Strip non-ASCII
/convert path/to/file.pdf --timeout 300  # Custom timeout per page
```

## Agent Pipeline
1. **Scouter** analyzes PDF → produces JSON report
2. **Router** selects optimal tool → produces routing decision
3. **Executor** runs tool with timeout → produces markdown + metrics
4. **Validator** quality-checks output → accepts or triggers retry

## Output
- Markdown file in `outputs/{pdf_stem}.md`
- JSON log in `logs/{pdf_stem}_convert.json`
- Frontmatter with source, tool, and timestamp

## Example
```
/convert test_pdfs/attention_is_all_you_need.pdf
```
Expected Scouter → doc_type: ACADEMIC, complexity: 4 → Router → Docling → ~140s (8 pages @ 3.44 pps)

## Flags
- `--strict`: Strip all non-ASCII characters from output
- `--timeout N`: Custom timeout per page in seconds (default: 60)
- `--no-retry`: Disable automatic fallback retry on validation failure
- `--tool X`: Force a specific tool, skip Router (debug only)
- `--verbose`: Show detailed agent output

## File Location
`scripts/convert_pdf.py` (or integrated into `main.py` CLI)
