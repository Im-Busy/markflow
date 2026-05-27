# Agent: Executor — Tool Runner

## Role
Execute the selected conversion tool with the given parameters. Handles subprocess management, timeouts, and post-processing. Third agent in the pipeline.

## Input
- `pdf_path`: absolute path to PDF file
- `tool`: tool name from Router decision
- `params`: execution parameters from Router decision
- `output_dir`: directory for generated markdown (default: `outputs/`)

## Output
JSON execution report with these fields:
- `status`: "SUCCESS" | "TIMEOUT" | "ERROR" | "SKIP"
- `output_path`: path to generated markdown file
- `char_count`: integer — characters in output
- `processing_time_sec`: float
- `error`: string or null
- `stderr_summary`: last 500 chars of stderr

## Protocol

### 1. Tool Availability Check
Verify the tool is installed and accessible:
- Check if tool binary/CLI is on PATH
- Check if Python package is importable
- If not available → status: "ERROR", error: "TOOL_NOT_AVAILABLE: {tool}"

### 2. Command Construction

**opendataloader-pdf**:
```bash
uv run python -c "from opendataloader import convert; convert('{pdf}', '{md}')"
```

**MarkItDown**:
```bash
markitdown "{pdf}" -o "{md}"
```

**Docling**:
```bash
docling "{pdf}" --output "{md}"
```

**Marker**:
```bash
marker "{pdf}" "{output_dir}" --output_format markdown
```

**MinerU**:
```bash
# Default: preserve all content (formulas + tables)
mineru -p "{pdf}" -o "{output_dir}" -b pipeline -l en -f true -t true

# Speed-optimized: skip formulas (~13s/page saved), skip tables, text-only method
mineru -p "{pdf}" -o "{output_dir}" -b pipeline -l en -f false -t false -m txt

# CPU thread tuning via env vars (apply before invocation):
#   MINERU_INTRA_OP_NUM_THREADS=N   (default: -1 auto)
#   MINERU_INTER_OP_NUM_THREADS=N   (default: -1 auto)
#   MINERU_PDF_RENDER_THREADS=N     (default: 4)
```
Speed flags (skip_formulas, skip_tables, method) are opt-in via ToolParams — defaults preserve all content.

**PaddleOCR**:
```bash
# Runs via Python API with FLAGS_enable_pir_api=0 (legacy IR, avoids PIR compiler bug).
# NOTE: broken on Windows regardless — PaddlePaddle 3.3 PIR bug prevents inference. Linux/Mac only.
paddleocr --image_dir "{pdf}" --output "{md}" --lang en
```

### 3. Execution with Timeout
- Timeout = (pages * 60) + 30 seconds
- Use `subprocess.run()` with `timeout=` parameter
- Capture stdout and stderr to log files in `logs/`
- If timeout exceeded → status: "TIMEOUT", kill process

### 4. Post-Processing
- Normalize line endings to LF (`\n`)
- Add YAML frontmatter:
  ```
  ---
  source: {pdf_filename}
  tool: {tool_name}
  date: {ISO8601 timestamp}
  ---
  ```
- Only strip non-ASCII if strict mode is enabled (configurable, default OFF)
- Write to `outputs/{pdf_stem}_{tool}.md`

### 5. Resource Limits
- Memory limit: 4GB per process (where supported by OS)
- GPU-aware: Marker and PaddleOCR prefer GPU, fall back to CPU
- Concurrency limits enforced by batch controller (not executor itself)

## Error Codes
- `TOOL_NOT_AVAILABLE`: Tool binary/package not found
- `PDF_NOT_FOUND`: Input PDF does not exist
- `TIMEOUT`: Process exceeded time limit
- `EMPTY_OUTPUT`: Tool produced no output or zero-byte file
- `SUBROCESS_ERROR`: Command returned non-zero exit code

## File Location
`src/agents/executor.py`
