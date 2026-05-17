"""Quick retry of broken tools on all PDFs."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_PDFS_DIR = PROJECT_ROOT / "test_pdfs"
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "benchmark"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TIMEOUT = 600
results: dict[str, dict] = {}

pdfs = sorted(TEST_PDFS_DIR.glob("*.pdf"))

for pdf_path in pdfs:
    name = pdf_path.name
    print(f"\n[{name}]")
    results[name] = {}

    # --- DOCLING (fixed: --to md) ---
    out_dir = OUTPUT_DIR / "docling"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"  docling...", end=" ", flush=True)
    start = time.perf_counter()
    try:
        r = subprocess.run(
            ["uv", "run", "docling", "convert", str(pdf_path), "--to", "md", "--output", str(out_dir)],
            capture_output=True, text=True, timeout=TIMEOUT,
        )
        elapsed = time.perf_counter() - start
        md_files = list(out_dir.glob("*.md"))
        if md_files:
            content = md_files[0].read_text(encoding="utf-8", errors="replace")
            results[name]["docling"] = {"status": "SUCCESS", "elapsed_s": round(elapsed, 1), "output_chars": len(content)}
            print(f"OK ({elapsed:.1f}s, {len(content)} chars)")
        else:
            results[name]["docling"] = {"status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": f"No output. stderr: {r.stderr.strip()[:300]}"}
            print("ERR")
    except subprocess.TimeoutExpired:
        elapsed = time.perf_counter() - start
        results[name]["docling"] = {"status": "TIMEOUT", "elapsed_s": round(elapsed, 1), "output_chars": 0}
        print("TIMEOUT")
    except Exception as e:
        results[name]["docling"] = {"status": "ERROR", "elapsed_s": 0, "output_chars": 0, "error_msg": str(e)[:300]}
        print(f"CRASH: {e}")

    # MARKER: broken (transformers.onnx incompatibility) - skip
    results[name]["marker"] = {"status": "SKIP", "elapsed_s": 0, "output_chars": 0, "error_msg": "transformers.onnx import error - version incompatibility"}
    print("SKIP (dependency conflict)")

    # MINERU: broken (API server hang) - skip
    results[name]["mineru"] = {"status": "SKIP", "elapsed_s": 0, "output_chars": 0, "error_msg": "mineru-api server hang - no output produced"}
    print("SKIP (mineru API hang)")

    # PADDLEOCR: works but very slow - skip for now
    results[name]["paddleocr"] = {"status": "SKIP", "elapsed_s": 0, "output_chars": 0, "error_msg": "paddleocr works but too slow for full suite (>5min per PDF)"}
    print("SKIP (too slow)")

# Save results
out_file = OUTPUT_DIR / "retry_results.json"
out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(f"\nSaved to {out_file}")
