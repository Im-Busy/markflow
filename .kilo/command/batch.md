# Command: /batch — Batch PDF Conversion

## Purpose
Batch convert all PDFs in a directory using the full agent pipeline.

## Usage
```
/batch path/to/pdf/dir/
/batch path/to/pdf/dir/ --concurrency 4
/batch path/to/pdf/dir/ --no-retry
/batch path/to/pdf/dir/ --group-by-tool
```

## Agent Pipeline
1. **Batch Controller** discovers all `.pdf` files in directory
2. **Parallel Scouting**: Run Scouter on all PDFs (max concurrency: 4)
3. **Batch Routing**: Run Router on all Scouter reports
4. **Grouped Execution**: Cluster PDFs by selected tool, process sequentially per cluster
5. **Validation**: Run Validator on each output; auto-retry failures with fallback
6. **Summary Report**: Generate batch summary in `logs/batch_report_{timestamp}.txt`

## Batch Protocol
```
1. PRE-SCAN PHASE:
   - For each PDF: run SCOUTER in parallel (max concurrency: 4)
   - Collect all reports

2. ROUTING PHASE:
   - Apply ROUTER to each scouter report
   - Group PDFs by selected tool to minimize tool-switching overhead

3. EXECUTION PHASE:
   - Process tool-clusters sequentially
   - Within each cluster: process PDFs in parallel (max concurrency: 2 per tool)
   - Memory-heavy tools (Marker, MinerU, PaddleOCR): concurrency=1
   - Track resource usage: memory, CPU

4. VALIDATION PHASE:
   - Run VALIDATOR on each output
   - Auto-retry failed items with fallback tool (max 1 retry)
   - Flag persistent failures for manual review

5. REPORTING:
   Generate summary:
   Total PDFs: {N}
   Successful: {X} ({X/N*100}%)
   Retried: {Y}
   Failed: {Z}

   Tool Usage:
   - opendataloader-pdf: {count} files, avg {pps} pps
   - MarkItDown: {count} files, avg {pps} pps
   - Docling: {count} files, avg {pps} pps
   - Marker: {count} files, avg {pps} pps
   - MinerU: {count} files, avg {pps} pps
   - PaddleOCR: {count} files, avg {pps} pps

   Avg Quality Score: {score}/5.0
   Total Processing Time: {seconds}s
   ```

## Flags
- `--concurrency N`: Max parallel Scouter operations (default: 4)
- `--group-by-tool`: Cluster PDFs by tool for batched execution (default: true)
- `--no-retry`: Disable automatic fallback retry
- `--strict`: Strip non-ASCII from all outputs
- `--resume`: Resume from checkpoint if previous batch was interrupted

## File Location
`scripts/batch_convert.py` (or integrated into `main.py` CLI)
