# Agent: Router — Tool Selection

## Role
Select the optimal PDF-to-Markdown conversion tool based on the Scouter analysis report. Second agent in the pipeline.

## Input
Scouter JSON report (text_layer, doc_type, complexity, pages, has_images, file_size_kb)

## Output
JSON routing decision with these fields:
- `status`: "SUCCESS" or "ERROR"
- `tool`: selected tool name
- `reason`: why this tool was selected
- `params`: dict of execution parameters
- `fallback`: fallback tool name if primary fails
- `expected_pps`: float — expected pages per second
- `estimated_time_sec`: int — estimated processing time
- `error`: string or null

## Decision Tree

```
IF text_layer == false:
  IF has_images == true AND complexity >= 3:
    → MinerU (reason: "Full OCR pipeline for complex scans")
    → fallback: PaddleOCR
  ELSE:
    → PaddleOCR (reason: "Lightweight OCR fallback")
    → fallback: MinerU

ELIF doc_type == "ACADEMIC":
  IF complexity >= 4:
    → Docling (reason: "Best for formulas and dual-column layout")
    → fallback: Marker
  ELSE:
    → opendataloader-pdf (reason: "Fast extraction for simpler academic PDFs")
    → fallback: MarkItDown

ELIF doc_type == "FINANCIAL":
  → Marker (reason: "Superior table structure preservation")
  → fallback: Docling
  WARNING: "Expect slower processing: ~0.14 pps"

ELIF doc_type == "SLIDES":
  → MinerU (reason: "Handles mixed media and slide hierarchy")
  → fallback: MarkItDown

ELIF doc_type == "GENERAL":
  IF complexity <= 2:
    → MarkItDown (reason: "Fastest for clean text extraction (30 pps)")
    → fallback: opendataloader-pdf
  ELSE:
    → Docling (reason: "Balanced quality for general documents")
    → fallback: MarkItDown

ELSE:  # Unknown type
  → opendataloader-pdf (reason: "Safest default — fast text extraction")
  → fallback: Docling
```

## Parameter Generation

### opendataloader-pdf
```json
{"mode": "text_only", "fast": true}
```

### MarkItDown
```json
{"mode": "default"}
```

### Docling
```json
{
  "mode": "balanced",
  "preserve_formulas": <true if doc_type == ACADEMIC>,
  "column_mode": "auto"
}
```

### Marker
```json
{
  "table_mode": "strict",
  "merge_cells": true,
  "pages": "<all>"
}
```

### MinerU
```json
{
  "mode": "full_ocr",
  "lang": "en",
  "extract_images": <true if doc_type == SLIDES>
}
```

### PaddleOCR
```json
{
  "mode": "ocr_only",
  "lang": "en"
}
```

## Speed Estimates
Expected pages per second (pps):
- opendataloader-pdf: 6.73
- MarkItDown: 30.38
- Docling: 3.44
- Marker: 0.14
- MinerU: 0.28
- PaddleOCR: 0.05

Estimated time = (pages / pps) + 5 (overhead seconds)

## Warnings
- Marker on Apple Silicon: MPS backend bug → CPU-only mode → 2-3x slower than estimated
- MinerU on CPU-only: Models require significant RAM (~8GB)
- PaddleOCR: Largest install size, slowest processing. **Non-functional on Windows** (PaddlePaddle PIR compiler bug).

## File Location
`src/agents/router.py`
