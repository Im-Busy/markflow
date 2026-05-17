"""Final benchmark: markitdown, opendataloader-pdf, docling on all PDFs."""
from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = PROJECT_ROOT / "test_pdfs"
OUT = PROJECT_ROOT / "outputs" / "benchmark"
JSON_PATH = OUT / "benchmark_results.json"
REPORT_PATH = OUT / "benchmark_report.md"
TIMEOUT = 600

pdfs = sorted(PDF_DIR.glob("*.pdf"))
results: list[dict] = []

for pdf in pdfs:
    name = pdf.name
    stem = pdf.stem
    pages = 0
    try:
        from pypdf import PdfReader
        pages = len(PdfReader(str(pdf)).pages)
    except Exception:
        pass
    size_kb = pdf.stat().st_size / 1024
    entry = {"pdf": name, "pages": pages, "file_size_kb": round(size_kb, 1), "tool_results": []}
    print(f"\n[{name}] {pages}p {size_kb:.0f}KB")

    # --- markitdown ---
    print(f"  markitdown...", end=" ", flush=True)
    out_file = OUT / "markitdown" / f"{stem}.md"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    try:
        r = subprocess.run(["markitdown", str(pdf), "-o", str(out_file)],
                          capture_output=True, text=True, timeout=TIMEOUT)
        elapsed = time.perf_counter() - start
        if r.returncode == 0 and out_file.exists():
            c = out_file.read_text(encoding="utf-8", errors="replace")
            entry["tool_results"].append({"tool": "markitdown", "status": "SUCCESS", "elapsed_s": round(elapsed, 1), "output_chars": len(c)})
            print(f"OK ({elapsed:.1f}s, {len(c)} chars)")
        else:
            entry["tool_results"].append({"tool": "markitdown", "status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": r.stderr[:200]})
            print(f"ERR: {r.stderr[:60]}")
    except subprocess.TimeoutExpired:
        elapsed = time.perf_counter() - start
        entry["tool_results"].append({"tool": "markitdown", "status": "TIMEOUT", "elapsed_s": round(elapsed, 1), "output_chars": 0})
        print("TIMEOUT")
    except Exception as e:
        entry["tool_results"].append({"tool": "markitdown", "status": "ERROR", "elapsed_s": 0, "output_chars": 0, "error_msg": str(e)[:200]})
        print(f"CRASH: {e}")

    # --- opendataloader-pdf ---
    print(f"  opendataloader-pdf...", end=" ", flush=True)
    out_dir = OUT / "opendataloader-pdf"
    out_dir.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    try:
        import opendataloader_pdf
        opendataloader_pdf.convert(input_path=[str(pdf)], output_dir=str(out_dir), format="markdown")
        elapsed = time.perf_counter() - start
        mds = sorted(out_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if mds:
            c = mds[0].read_text(encoding="utf-8", errors="replace")
            entry["tool_results"].append({"tool": "opendataloader-pdf", "status": "SUCCESS", "elapsed_s": round(elapsed, 1), "output_chars": len(c)})
            print(f"OK ({elapsed:.1f}s, {len(c)} chars)")
        else:
            entry["tool_results"].append({"tool": "opendataloader-pdf", "status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": "No .md output"})
            print("ERR: No output")
    except Exception as e:
        elapsed = time.perf_counter() - start
        entry["tool_results"].append({"tool": "opendataloader-pdf", "status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": str(e)[:200]})
        print(f"ERR: {str(e)[:80]}")

    # --- docling ---
    print(f"  docling...", end=" ", flush=True)
    out_dir = OUT / "docling"
    out_dir.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    try:
        r = subprocess.run(["docling", str(pdf), "--to", "md", "--output", str(out_dir)],
                          capture_output=True, text=True, timeout=TIMEOUT)
        elapsed = time.perf_counter() - start
        mds = sorted(out_dir.glob(f"{stem}*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not mds:
            mds = sorted(out_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if mds:
            c = mds[0].read_text(encoding="utf-8", errors="replace")
            entry["tool_results"].append({"tool": "docling", "status": "SUCCESS", "elapsed_s": round(elapsed, 1), "output_chars": len(c)})
            print(f"OK ({elapsed:.1f}s, {len(c)} chars)")
        else:
            entry["tool_results"].append({"tool": "docling", "status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": r.stderr[:200]})
            print(f"ERR: No .md output")
    except subprocess.TimeoutExpired:
        elapsed = time.perf_counter() - start
        entry["tool_results"].append({"tool": "docling", "status": "TIMEOUT", "elapsed_s": round(elapsed, 1), "output_chars": 0})
        print("TIMEOUT")
    except Exception as e:
        elapsed = time.perf_counter() - start
        entry["tool_results"].append({"tool": "docling", "status": "ERROR", "elapsed_s": round(elapsed, 1), "output_chars": 0, "error_msg": str(e)[:200]})
        print(f"CRASH: {str(e)[:80]}")

    results.append(entry)

# Save JSON
JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
JSON_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")

# Generate report
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
tool_names = ["markitdown", "opendataloader-pdf", "docling"]
lines = [
    "# PDF-to-Markdown Benchmark Report",
    f"**Generated:** {now}",
    f"**Suite:** {len(pdfs)} PDFs x 3 tools (markitdown, opendataloader-pdf, docling)",
    f"**Note:** marker, mineru, paddleocr excluded — environment incompatibilities (see MEMORY.md)",
    "", "---", "",
    "## Summary",
    "",
    "| Tool | Total | OK | ERR | TIMEOUT | Rate | Avg Time | Avg Chars |",
    "|------|-------|----|-----|---------|------|----------|-----------|",
]

stats = {t: {"ok": 0, "err": 0, "to": 0, "time": 0.0, "chars": 0} for t in tool_names}
for entry in results:
    for tr in entry["tool_results"]:
        s = stats[tr["tool"]]
        if tr["status"] == "SUCCESS":
            s["ok"] += 1
            s["time"] += tr["elapsed_s"]
            s["chars"] += tr["output_chars"]
        elif tr["status"] == "TIMEOUT":
            s["to"] += 1
        else:
            s["err"] += 1

for t in tool_names:
    s = stats[t]
    total = s["ok"] + s["err"] + s["to"]
    rate = f"{s['ok']/total*100:.0f}%" if total else "-"
    avg_t = f"{s['time']/s['ok']:.1f}s" if s["ok"] else "-"
    avg_c = f"{s['chars']/s['ok']:.0f}" if s["ok"] else "-"
    lines.append(f"| {t} | {total} | {s['ok']} | {s['err']} | {s['to']} | {rate} | {avg_t} | {avg_c} |")

lines += ["", "---", "", "## Per-PDF Results", ""]

for entry in results:
    lines.append(f"### {entry['pdf']} ({entry['pages']}p, {entry['file_size_kb']:.0f}KB)")
    lines.append("| Tool | Status | Time(s) | Chars |")
    lines.append("|------|--------|---------|-------|")
    best_tool, best_chars = None, 0
    for tr in entry["tool_results"]:
        icon = {"SUCCESS": "OK", "TIMEOUT": "TO", "ERROR": "ERR"}[tr["status"]]
        t_s = f"{tr['elapsed_s']:.1f}" if tr["elapsed_s"] else "-"
        c_s = str(tr["output_chars"]) if tr["status"] == "SUCCESS" else "-"
        lines.append(f"| {tr['tool']} | {icon} | {t_s} | {c_s} |")
        if tr["status"] == "SUCCESS" and tr["output_chars"] > best_chars:
            best_chars, best_tool = tr["output_chars"], tr["tool"]
    if best_tool:
        lines.append(f"\n**Best:** {best_tool} ({best_chars} chars)")
    lines.append("")

report = "\n".join(lines)
REPORT_PATH.write_text(report, encoding="utf-8")
print(f"\n\nJSON: {JSON_PATH}")
print(f"Report: {REPORT_PATH}")
print()
print(report)
