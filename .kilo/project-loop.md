# Project Decision Loop: DEEPEN / BROADEN / PIVOT / CONCLUDE

This project builds a PDF-to-Markdown batch processor. After each phase or experiment, evaluate the evidence against ALL four directions. Hardest gate first — if CONCLUDE triggers, it wins. Otherwise, prefer DEEPEN over BROADEN over PIVOT.

## How to Decide

After every completed phase or significant experiment, evaluate the evidence against ALL four directions before choosing.

## DEEPEN — A Result Raises Follow-Up Questions

**Trigger:** The current implementation is showing promise, but specific weaknesses or gaps remain.

**PDF-specific scenarios:**
- Tool works on text-layer PDFs but fails on dual-column → deepen layout detection in Scouter
- Quality is good but speed is unacceptable → deepen parallel execution in Executor
- A tool produces occasional gibberish for certain fonts → deepen preprocessing or font handling
- Char retention passes but structure score is low → deepen heading/table detection in Validator
- One tool dominates results — others underused → deepen Scouter routing logic
- Batch processing works but memory blows up on large PDF sets → deepen resource management

**Action:** Generate sub-tasks that drill into the specific weakness. Do NOT change the overall pipeline architecture.

## BROADEN — Current Implementation is Solid, Apply to More

**Trigger:** The pipeline passes quality gates and produces acceptable output, but the same methodology could cover more ground.

**PDF-specific scenarios:**
- 6-tool pipeline works → broaden to additional converters (pymupdf4llm, pdfplumber, etc.)
- Text-layer routing works → broaden to image-preprocessing for better OCR input
- Basic validation metrics work → broaden to semantic quality metrics (BLEU, readability)
- Single-PDF conversion works → broaden to directory watcher / auto-batch mode
- CLI interface works → broaden to REST API, Gradio UI, or MCP server
- Markdown output works → broaden to JSON, HTML, or DocTags export formats

**Gate before broadening:** The base pipeline must pass its quality gates first. Never broaden a broken pipeline.

## PIVOT — Results Invalidate Key Assumptions

**Trigger:** Evidence contradicts a core assumption. Minor fixes won't save the approach.

**PDF-specific scenarios:**
- A tool is abandoned upstream → pivot to alternative with similar capabilities
- Quality metrics show ALL tools produce unacceptable output for a PDF type → pivot to hybrid/combo approach
- Speed is intolerable even with parallelization → pivot to cloud/batch processing architecture
- The tool taxonomy (6 tools, 5 PDF types) is wrong — Scouter misclassifies everything → pivot classification strategy
- Environment differences (Linux vs macOS vs Windows) break half the tools → pivot to Docker-based execution

**Crucial distinction:** A single failed conversion is NOT a pivot trigger. Pivot only when (a) multiple independent experiments converge on failure, or (b) a fundamental assumption is proven false.

## CONCLUDE — Sufficient Evidence for a Decision

### CONCLUDE: DEPLOY
- All deployable tools accessible from CLI with >95% success rate on text-layer PDFs
- Note: PaddleOCR excluded on Windows; Marker requires GPU for practical throughput
- Quality gates pass: char retention >0.7, structure score >=2, no catastrophic errors
- Batch processing stable for >50 PDFs without memory leaks
- **Action:** Deploy as pip-installable package, freeze API, write docs

### CONCLUDE: ARCHIVE
- A tool consistently fails across ALL 5 PDF types after retry
- Quality never exceeds poor (structure <2) despite routing optimization
- **Action:** Document tool limitations in project-rules.md. Remove from default pipeline. Keep as opt-in.

### CONCLUDE: ACCEPT LIMITS
- OCR tools (PaddleOCR/MinerU) will never match text-layer extraction speed — accept 100x penalty
- No single tool dominates ALL scenarios — multi-tool routing is the ceiling
- Live speed monitoring will always be approximate (system load variance)
- **Action:** Document known limitations. Ship with what works.

## Decision Heuristics

| Metric | DEEPEN | BROADEN | PIVOT | CONCLUDE (DEPLOY) |
|--------|--------|---------|-------|-------------------|
| Text retention | 0.5–0.7 | >0.7 | <0.3 (all tools) | >0.7 stable |
| Structure score | 2–3 | >3 | <1 (all tools) | >=2 stable |
| Pipeline success rate | 70–90% | >90% | <50% | >90% stable |
| Avg processing time | 2–10s/page | <2s/page | >30s/page (all tools) | <5s/page |
| Tool coverage | 3-5 PDF types | >5 types | 1 type | All 5 types |

## Loop Protocol

Each session:
1. **Read MEMORY.md** — know current objective and state
2. **Read `progress_docs/plans/full.md`** — know the master plan (if it exists)
3. **Run tool check** — `/tool-check` to verify tool availability
4. **Execute** — work on highest-priority open task
5. **Validate** — run test conversion, check metrics against quality gates
6. **Decide direction** — DEEPEN / BROADEN / PIVOT / CONCLUDE
7. **Update MEMORY.md** — with new state and next steps
8. **Create handover** — if session ending, update `progress_docs/handovers/`
