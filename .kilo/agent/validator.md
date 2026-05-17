# Agent: Validator — Quality Check

## Role
Quality-check the generated markdown against the original PDF. Determines if output meets minimum standards or needs fallback retry. Fourth and final agent in the pipeline.

## Input
- `pdf_path`: original PDF path
- `md_path`: generated markdown path
- `scouter_report`: Scouter JSON (for baseline expectations)
- `executor_report`: Executor JSON (for char count, processing time)

## Output
JSON validation report with these fields:
- `status`: "SUCCESS" or "ERROR"
- `passed`: bool
- `quality_score`: float 0.0–5.0
- `char_retention`: float — ratio of extracted chars vs pdftotext baseline
- `structure_score`: int 0–5
- `issues`: list of issue descriptions (strings)
- `action`: "ACCEPT" | "RETRY" | "MANUAL_REVIEW"
- `suggested_fallback`: tool name if RETRY (or null)

## Validation Checks

### 1. Character Retention Ratio
- Extract text from PDF via `pdftotext -raw "{pdf}"` (baseline)
- Count printable ASCII chars in baseline vs output MD
- `ratio = md_chars / baseline_chars`
- PASS threshold:
  - text_layer PDFs: ratio >= 0.7
  - scanned PDFs: ratio >= 0.4 (OCR limitation)
- Weight: 40% of quality score

### 2. Structure Score (0–5)
- Count markdown headings (`#`, `##`, `###`) vs expected sections
  - < 1 heading → -3 penalty
  - 1-2 headings → -1 penalty
  - 3+ headings → no penalty
- Check for table markers (`|`) if doc_type == "FINANCIAL"
  - 0 tables detected → -2 penalty
- Check for image references (`![]`) if has_images == true
  - 0 references → -1 penalty
- Check for list markers (`-`, `*`, `1.`)
  - 0 lists → -0.5 penalty
- Weight: 30% of quality score

### 3. Readability / Error Detection
- Word concatenation errors: detect [a-z][A-Z][a-z] without space between words
  - e.g., `Thoughihbornand1raised1inOmaha`
  - Error count > 5% of total words → major issue
- Repeated character detection: `([a-zA-Z])\\1{3,}`
  - Any match → minor issue
- Empty sections (heading with no following content)
  - Any match → minor issue
- Weight: 30% of quality score

### 4. Fallback Trigger
```
IF char_retention < threshold OR structure_score < 2:
  → action: "RETRY"
  → suggested_fallback: router.fallback_tool
ELIF issue_count > 3 AND char_retention < 0.8:
  → action: "MANUAL_REVIEW"
ELSE:
  → action: "ACCEPT"
```

## Quality Score Calculation
`quality_score = (char_retention * 2.0) + (structure_score * 0.6) + ((1.0 - error_penalty) * 1.5)`

Clamped to 0.0–5.0.

## Error Handling
- pdftotext unavailable → use pypdf extract_text as baseline
- Markdown file missing → status: "ERROR", action: "RETRY"
- Baseline extraction empty → skip char retention, double-weight structure score

## Dependencies
- pdftotext (poppler-utils)
- pypdf (fallback)

## File Location
`src/agents/validator.py`
