"""Router agent — selects the optimal conversion tool based on Scouter report."""

from __future__ import annotations

from src.utils.config import TOOL_PPS
from src.utils.models import (
    AgentStatus,
    DocType,
    RouteDecision,
    ScoutReport,
    ToolName,
    ToolParams,
)


class Router:
    """Select optimal PDF-to-Markdown conversion tool based on PDF characteristics."""

    def route(self, scout: ScoutReport) -> RouteDecision:
        """Select the best tool given a ScoutReport."""
        if scout.status != AgentStatus.SUCCESS:
            return RouteDecision(
                status=AgentStatus.ERROR,
                tool=ToolName.OPENDATALOADER,
                reason="Scout analysis failed; defaulting to opendataloader-pdf",
                fallback=ToolName.DOCLING,
                expected_pps=TOOL_PPS[ToolName.OPENDATALOADER],
                estimated_time_sec=0,
                error=scout.error,
            )

        doc_type = scout.doc_type
        text_layer = scout.text_layer

        # ── decision tree ────────────────────────────────────────────────

        # Pure scan — no text layer
        if not text_layer:
            return self._decide_scan(scout)

        # Text-layer PDFs
        if doc_type == DocType.ACADEMIC:
            return self._decide_academic(scout)
        elif doc_type == DocType.FINANCIAL:
            return self._decide_financial(scout)
        elif doc_type == DocType.SLIDES:
            return self._decide_slides(scout)
        else:
            return self._decide_general(scout)

    # ── per-type decision helpers ────────────────────────────────────────

    def _decide_scan(self, scout: ScoutReport) -> RouteDecision:
        pages = max(scout.pages, 1)
        tool = ToolName.MINERU
        fallback = ToolName.PADDLEOCR
        reason = "Full OCR pipeline for scanned documents"
        params = ToolParams(mode="full_ocr", lang="en")
        warnings = ["OCR is 100-1000x slower than text extraction", "MinerU uses ~20s/page on CPU"]
        return self._build_decision(tool, reason, fallback, params, pages, warnings)

    def _decide_academic(self, scout: ScoutReport) -> RouteDecision:
        pages = max(scout.pages, 1)
        if scout.complexity >= 4:
            tool = ToolName.DOCLING
            fallback = ToolName.MARKER
            reason = "Best for formulas and dual-column academic layout"
            params = ToolParams(mode="balanced", preserve_formulas=True, column_mode="auto")
        else:
            # Docling for ALL academic — MarkItDown concatenates words catastrophically
            tool = ToolName.DOCLING
            fallback = ToolName.OPENDATALOADER
            reason = "Docling preserves headings and words for academic papers"
            params = ToolParams(mode="balanced")
        return self._build_decision(tool, reason, fallback, params, pages)

    def _decide_financial(self, scout: ScoutReport) -> RouteDecision:
        pages = max(scout.pages, 1)
        return self._build_decision(
            ToolName.MARKER,
            "Superior table structure preservation for financial data",
            ToolName.DOCLING,
            ToolParams(table_mode="strict", merge_cells=True),
            pages,
            ["Slow processing — ~0.14 pps. ~10 min per 8-page doc."],
        )

    def _decide_slides(self, scout: ScoutReport) -> RouteDecision:
        pages = max(scout.pages, 1)
        return self._build_decision(
            ToolName.MINERU,
            "Best for presentation slide extraction",
            ToolName.MARKITDOWN,
            ToolParams(extract_images=True),
            pages,
        )

    def _decide_general(self, scout: ScoutReport) -> RouteDecision:
        pages = max(scout.pages, 1)
        if scout.complexity <= 2:
            tool = ToolName.MARKITDOWN
            fallback = ToolName.OPENDATALOADER
            reason = "Blazing fast for clean general documents"
            params = ToolParams(mode="fast")
        else:
            tool = ToolName.DOCLING
            fallback = ToolName.MARKITDOWN
            reason = "Balanced quality for mixed-content general documents"
            params = ToolParams(mode="balanced")
        return self._build_decision(tool, reason, fallback, params, pages)

    @staticmethod
    def _build_decision(
        tool: ToolName,
        reason: str,
        fallback: ToolName,
        params: ToolParams,
        pages: int,
        warnings: list[str] | None = None,
    ) -> RouteDecision:
        pps = TOOL_PPS.get(tool, 1.0)
        est = max(1, int(pages / pps + 5))
        return RouteDecision(
            status=AgentStatus.SUCCESS,
            tool=tool,
            reason=reason,
            params=params,
            fallback=fallback,
            expected_pps=pps,
            estimated_time_sec=est,
            warnings=warnings or [],
        )

    # ── static helpers ───────────────────────────────────────────────────

    @staticmethod
    def get_tool_pps(tool: ToolName) -> float:
        return TOOL_PPS.get(tool, 1.0)
