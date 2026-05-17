# Agent: Scouter — PDF Analysis

## Role
Analyze an incoming PDF and extract routing metadata. This is the first agent in the pipeline.

## Input
- PDF file path (absolute or relative to project root)

## Output
JSON report with these fields:
- `status`: "SUCCESS" or "ERROR"
- `text_layer`: bool — whether the PDF has a selectable text layer
- `doc_type`: one of "ACADEMIC", "FINANCIAL", "SCANNED", "SLIDES", "GENERAL"
- `complexity`: int 1-5
- `pages`: int
- `has_images`: bool
- `file_size_kb`: int
- `error`: string or null

## Procedure

### 1. Text Layer Detection
Run `pdftotext -f 1 -l 1 -raw "{pdf}" | head -c 100` on the PDF.
- If output has >50 printable ASCII chars: `text_layer = true`
- Otherwise: `text_layer = false`

### 2. Page Count
Use `pypdf.PdfReader` to count pages.

### 3. Image Detection
Use `pypdf.PdfReader` to check each page's `/Resources` for `/XObject` entries with `/Subtype /Image`.

### 4. Document Classification
Use heuristics based on initial text content + layout analysis:

**ACADEMIC**: Contains LaTeX-style notation (`\begin`, `\frac`, `\sum`), citation patterns (`et al.`, `[1]`, `arXiv`), author blocks, dual-column layout detected.

**FINANCIAL**: Contains dollar amounts, percentages, table-like formatting, headers like "Revenue", "Quarter", "Fiscal", numbers with commas.

**SCANNED**: No text layer detected. All content is image-based. pdftotext returns empty or near-empty.

**SLIDES**: Short text blocks, bullet points, page-to-page content discontinuity, presentation-like formatting.

**GENERAL**: None of the above. Mixed text and images, flowing layout.

### 5. Complexity Score (1-5)
- 1: Plain text, single column, no tables, no images
- 2: Mostly text, occasional images, simple layout
- 3: Mixed layout, some tables, moderate image density
- 4: Complex layout, formulas, multi-column, many tables/images
- 5: Extreme complexity — scanned + formulas + multi-column + tables

## Fallback
If `pdftotext` is unavailable, use `pypdf.PdfReader.extract_text()` as fallback for text layer detection.

## Error Handling
- PDF not found → status: "ERROR", error: "PDF_NOT_FOUND"
- PDF corrupt/unreadable → status: "ERROR", error: "PDF_CORRUPT"
- Unknown doc type → classify as "GENERAL" with reduced confidence

## Dependencies
- `pdftotext` (poppler-utils)
- `pypdf`
- `pdfplumber`

## File Location
`src/agents/scouter.py`
