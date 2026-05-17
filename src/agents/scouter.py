"""Scouter agent — analyzes PDF to extract routing metadata.

Procedure:
1. Probe text layer via pdftotext (fallback: pypdf)
2. Count pages and detect image objects via pypdf
3. Classify document type from text content and layout heuristics
4. Score complexity 1-5
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from loguru import logger

from src.utils.models import AgentStatus, DocType, ScoutReport

_MIN_PRINTABLE_CHARS = 50
_MIN_TEXT_SAMPLE_LEN = 200

_ACADEMIC_KEYWORDS: list[str] = [
    r"\begin", r"\frac", r"\sum", "et al.", "arXiv", "abstract",
    "introduction", "conclusion", "references", "acknowledgment",
    "proceedings", "journal", "conference", "university", "department",
]
_FINANCIAL_KEYWORDS: list[str] = [
    "revenue", "quarter", "fiscal", "earnings", "shareholder",
    "dividend", "balance sheet", "income statement", "cash flow",
    "annual report", "million", "billion", "nasdaq", "nyse",
    "portfolio", "assets", "liabilities", "equity",
]
_SLIDE_INDICATORS: list[str] = [
    "slide", "presentation", "lecture", "outline", "agenda",
]


class Scouter:
    """Analyze PDF to extract routing metadata for the Router agent."""

    def __init__(self, pdftotext_bin: str | None = None) -> None:
        self._pdftotext = pdftotext_bin or "pdftotext"

    def scout(self, pdf_path: Path) -> ScoutReport:
        """Analyze a PDF and return a ScoutReport."""
        if not pdf_path.exists():
            return ScoutReport(
                status=AgentStatus.ERROR,
                pdf_path=pdf_path,
                text_layer=False,
                doc_type=DocType.GENERAL,
                complexity=1,
                pages=0,
                has_images=False,
                file_size_kb=0,
                error=f"PDF_NOT_FOUND: {pdf_path}",
            )

        file_size_kb = int(pdf_path.stat().st_size / 1024)

        try:
            text_sample, text_layer = self._probe_text_layer(pdf_path)
        except Exception as e:
            logger.warning(f"Text layer probe failed for {pdf_path}: {e}")
            text_sample, text_layer = "", False

        try:
            pages, has_images = self._extract_pdf_meta(pdf_path)
        except Exception as e:
            logger.error(f"PDF metadata extraction failed for {pdf_path}: {e}")
            return ScoutReport(
                status=AgentStatus.ERROR,
                pdf_path=pdf_path,
                text_layer=text_layer,
                doc_type=DocType.GENERAL,
                complexity=1,
                pages=0,
                has_images=False,
                file_size_kb=file_size_kb,
                text_sample=text_sample,
                error=f"PDF_CORRUPT: {e}",
            )

        doc_type = self._classify(text_sample, text_layer, pages)
        complexity = self._score_complexity(doc_type, text_layer, has_images, pages, text_sample)

        return ScoutReport(
            status=AgentStatus.SUCCESS,
            pdf_path=pdf_path,
            text_layer=text_layer,
            doc_type=doc_type,
            complexity=complexity,
            pages=pages,
            has_images=has_images,
            file_size_kb=file_size_kb,
            text_sample=text_sample[:_MIN_TEXT_SAMPLE_LEN],
        )

    # ── text layer probe ─────────────────────────────────────────────────

    def _probe_text_layer(self, pdf_path: Path) -> tuple[str, bool]:
        """Extract first page text via pdftotext. Fallback to pypdf."""
        try:
            result = subprocess.run(
                [self._pdftotext, "-f", "1", "-l", "1", "-raw", str(pdf_path), "-"],
                capture_output=True, text=True, timeout=15,
                encoding="utf-8", errors="replace",
            )
            text = (result.stdout or "").strip()
            printable = sum(1 for c in text if c.isprintable())
            return text, printable > _MIN_PRINTABLE_CHARS
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        try:
            import pypdf
            reader = pypdf.PdfReader(str(pdf_path))
            text = ""
            if len(reader.pages) > 0:
                extracted = reader.pages[0].extract_text()
                text = (extracted or "").strip()
            printable = sum(1 for c in text if c.isprintable())
            return text, printable > _MIN_PRINTABLE_CHARS
        except Exception:
            return "", False

    # ── PDF metadata ─────────────────────────────────────────────────────

    def _extract_pdf_meta(self, pdf_path: Path) -> tuple[int, bool]:
        """Extract page count and check for image objects using pypdf."""
        try:
            import pypdf
            reader = pypdf.PdfReader(str(pdf_path))
            pages = len(reader.pages)
            has_images = self._check_for_images(reader)
            return pages, has_images
        except Exception:
            return 0, False

    @staticmethod
    def _check_for_images(reader) -> bool:
        """Check if any page contains image XObjects."""
        for page in reader.pages:
            resources = page.get("/Resources", {})
            if not resources:
                continue
            xobjects = resources.get("/XObject", {})
            if not xobjects:
                continue
            for obj_ref in xobjects:
                obj = xobjects[obj_ref]
                if isinstance(obj, dict) and obj.get("/Subtype") == "/Image":
                    return True
                try:
                    resolved = obj.get_object()
                    if isinstance(resolved, dict) and resolved.get("/Subtype") == "/Image":
                        return True
                except Exception:
                    continue
        return False

    # ── classification ───────────────────────────────────────────────────

    def _classify(self, text: str, text_layer: bool, pages: int) -> DocType:
        """Classify PDF into one of 5 document types."""
        if not text_layer:
            return DocType.SCANNED

        text_lower = text.lower()

        # Academic: LaTeX, citations, formal structure
        academic_count = sum(1 for kw in _ACADEMIC_KEYWORDS if kw.lower() in text_lower)
        if academic_count >= 2:
            return DocType.ACADEMIC

        # Financial: dollar signs, tables, report keywords
        financial_count = sum(1 for kw in _FINANCIAL_KEYWORDS if kw.lower() in text_lower)
        has_dollar = "$" in text or "usd" in text_lower or "%" in text
        if financial_count >= 2 or (financial_count >= 1 and has_dollar):
            return DocType.FINANCIAL

        # Slide indicators: short lines, bullet chars, presentation terms
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        short_lines = sum(1 for line in lines if len(line) < 80)
        bullet_count = sum(1 for line in lines if line.startswith(("\u2022", "-", "*", "\u2023")))
        slide_signals = sum(1 for kw in _SLIDE_INDICATORS if kw in text_lower)
        is_short_document = pages <= 20 and short_lines > max(len(lines) * 0.5, 5)
        if is_short_document and (bullet_count >= 3 or slide_signals >= 1):
            return DocType.SLIDES

        return DocType.GENERAL

    # ── complexity scoring ───────────────────────────────────────────────

    @staticmethod
    def _score_complexity(
        doc_type: DocType, text_layer: bool, has_images: bool, pages: int, text: str
    ) -> int:
        """Score document complexity 1-5."""
        score = 1

        if not text_layer:
            score += 1  # Scanned always harder
        if has_images:
            score += 1
        if pages > 20:
            score += 1
        if doc_type in (DocType.ACADEMIC, DocType.FINANCIAL, DocType.SCANNED):
            score += 1
        if doc_type == DocType.SCANNED and has_images:
            score += 1

        text_lower = text.lower()
        if "table" in text_lower and any(c in text for c in "||\u2502"):
            score += 1

        return min(score, 5)
