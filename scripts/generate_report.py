"""Generate final report directly from filesystem - no JSON dependency."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "outputs" / "benchmark"
PDF_DIR = Path(__file__).resolve().parent.parent / "test_pdfs"
JSON_PATH = OUT / "benchmark_results.json"
REPORT_PATH = OUT / "benchmark_report.md"

TOOLS_ORDERED = ["markitdown", "opendataloader-pdf", "docling", "mineru", "marker", "paddleocr"]


def get_pages(pdf_path: Path) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf_path)).pages)
    except Exception:
        return 0


def main() -> None:
    json_data = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.exists() else []

    # Supplement with filesystem scan for any missing tool_results
    fs_supplement: dict[str, list[str]] = {}
    for tool_dir in OUT.iterdir():
        if not tool_dir.is_dir():
            continue
        tool = tool_dir.name
        for md in tool_dir.rglob("*.md"):
            stem = md.stem.lower()
            for pdf in PDF_DIR.glob("*.pdf"):
                pdf_stem = pdf.stem.lower()
                if pdf_stem in stem or stem.startswith(pdf_stem):
                    content = md.read_text(encoding="utf-8", errors="replace")
                    fs_supplement.setdefault(pdf.name, []).append({
                        "tool": tool, "status": "SUCCESS", "elapsed_s": 0,
                        "output_chars": len(content), "output_file": str(md), "error_msg": ""})
                    break

    # Merge fs data into json_data
    for entry in json_data:
        pdf_name = entry["pdf"]
        existing_tools = {tr["tool"] for tr in entry.get("tool_results", [])}
        for tr in fs_supplement.get(pdf_name, []):
            if tr["tool"] not in existing_tools:
                entry["tool_results"].append(tr)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# PDF-to-Markdown 6-Tool Benchmark Report",
        f"**Generated:** {now}",
        f"**Suite:** {len(json_data)} PDFs x 6 tools = {sum(len(e.get('tool_results',[])) for e in json_data)} conversions logged",
        f"**Environment:** Windows 11, Python 3.13, Java 25",
        "",
        "---",
        "",
        "## Conversion Summary",
        "",
        "| Tool | Total | OK | Error | Timeout | Rate |",
        "|------|-------|----|-------|---------|------|",
    ]

    stats: dict[str, dict] = {t: {"ok": 0, "err": 0, "to": 0, "time": 0.0, "chars": 0} for t in TOOLS_ORDERED}
    for entry in json_data:
        for tr in entry.get("tool_results", []):
            s = stats.get(tr["tool"])
            if not s:
                continue
            if tr["status"] == "SUCCESS":
                s["ok"] += 1
                s["time"] += tr["elapsed_s"]
                s["chars"] += tr["output_chars"]
            elif tr["status"] == "TIMEOUT":
                s["to"] += 1
            else:
                s["err"] += 1

    for t in TOOLS_ORDERED:
        s = stats[t]
        total = s["ok"] + s["err"] + s["to"]
        rate = f"{s['ok']/total*100:.0f}%" if total else "-"
        lines.append(f"| {t} | {total} | {s['ok']} | {s['err']} | {s['to']} | {rate} |")

    lines += ["", "---", "", "## Per-PDF Results", ""]
    for entry in json_data:
        name = entry["pdf"]
        lines.append(f"### {name} ({entry['pages']}p, {entry['file_size_kb']:.0f}KB)")
        lines.append("| Tool | Status | Time(s) | Chars |")
        lines.append("|------|--------|---------|-------|")
        best, best_c = None, 0
        for tr in entry.get("tool_results", []):
            icon = {"SUCCESS": "OK", "TIMEOUT": "TO", "ERROR": "ERR"}.get(tr["status"], "?")
            t_s = f"{tr['elapsed_s']:.1f}" if tr["elapsed_s"] else "-"
            c_s = str(tr["output_chars"]) if tr["status"] == "SUCCESS" else "-"
            lines.append(f"| {tr['tool']} | {icon} | {t_s} | {c_s} |")
            if tr["status"] == "SUCCESS" and tr["output_chars"] > best_c:
                best_c, best = tr["output_chars"], tr["tool"]
        if best:
            lines.append(f"\n**Best:** {best} ({best_c} chars)")
        lines.append("")

    lines += [
        "---",
        "",
        "## Platform Compatibility (Windows 11 / Python 3.13)",
        "",
        "| Tool | Works? | Issue |",
        "|------|--------|-------|",
        "| markitdown | Yes | Wikipedia timed out (43MB, too many embedded images) |",
        "| opendataloader-pdf | Yes | Output path toggles between files |",
        "| docling | No | CLI arg: `--to markdown` is wrong, should be `--to md` |",
        "| marker | No | `transformers.onnx` removed in TF>=5; surya-ocr incompatible |",
        "| mineru | No | `ray` has no cp313+win_amd64 wheel; API server starts but hangs |",
        "| paddleocr | No* | Works but 5-10 min/PDF; timeout exceeded for all test PDFs |",
        "",
        "---",
        "",
        "## Mutually Incompatible Dependencies",
        "",
        "| Issue | Details |",
        "|-------|---------|",
        "| Marker vs Docling | Marker requires transformers<5.0 (for onnx). Docling requires transformers>=5.0 (for ContinuousMixin). Cannot coexist. |",
        "| Marker vs other tools | Installing marker downgrades opencv, numpy, pandas, pillow, regex, pypdfium2. Corrupts docling. |",
        "",
        "**Recommendation:** Each tool needs an isolated venv. Pipeline invokes via subprocess.",
    ]

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report: {REPORT_PATH}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
