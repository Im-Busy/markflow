"""Validator agent — quality-checks converted markdown against original PDF.

Checks:
1. Char retention ratio vs pdftotext baseline
2. Structure score (headings, tables, images, lists)
3. Readability / error detection (word concatenation, repeated chars)
4. Triggers fallback retry if quality insufficient
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


from src.utils.models import (
    AgentStatus,
    ExecutionReport,
    RouteDecision,
    ScoutReport,
    ToolName,
    ValidationAction,
    ValidationReport,
)


class Validator:
    """Quality-check markdown output against original PDF."""

    def __init__(self, pdftotext_bin: str | None = None) -> None:
        self._pdftotext = pdftotext_bin or "pdftotext"

    def validate(
        self,
        pdf_path: Path,
        md_path: Path,
        scout: ScoutReport,
        execution: ExecutionReport,
        route: RouteDecision,
    ) -> ValidationReport:
        """Run all validation checks and return a report."""
        if execution.status == AgentStatus.ERROR or execution.status == AgentStatus.TIMEOUT:
            return ValidationReport(
                status=AgentStatus.ERROR,
                passed=False,
                action=ValidationAction.RETRY,
                suggested_fallback=route.fallback,
                error=execution.error or "Executor failed",
            )

        if not md_path or not md_path.exists():
            return ValidationReport(
                status=AgentStatus.ERROR,
                passed=False,
                action=ValidationAction.RETRY,
                suggested_fallback=route.fallback,
                error="OUTPUT_MISSING: Markdown file not found",
            )

        issues: list[str] = []

        baseline_chars = self._get_baseline_chars(pdf_path)
        md_chars = execution.char_count

        char_retention = self._calc_char_retention(md_chars, baseline_chars, scout.text_layer)
        structure_score = self._calc_structure(md_path, scout)
        readability_issues = self._check_readability(md_path)
        issues.extend(readability_issues)

        # Threshold-gate the results
        min_retention = 0.7 if scout.text_layer else 0.4
        min_structure = 2

        if char_retention < 0.3:
            issues.append(f"SEVERE char loss: retention={char_retention:.2f}")

        passed = char_retention >= min_retention and structure_score >= min_structure

        if char_retention < min_retention:
            issues.append(
                f"Char retention {char_retention:.2f} below threshold {min_retention}"
            )
        if structure_score < min_structure:
            issues.append(
                f"Structure score {structure_score} below threshold {min_structure}"
            )

        # Quality score 0.0 - 5.0
        error_penalty = min(0.5, len(readability_issues) * 0.15)
        quality_score = round(
            (char_retention * 2.0)
            + (structure_score * 0.6)
            + ((1.0 - error_penalty) * 1.5),
            1,
        )
        quality_score = max(0.0, min(5.0, quality_score))

        action = self._decide_action(
            passed, char_retention, structure_score, issues, route.fallback
        )

        return ValidationReport(
            status=AgentStatus.SUCCESS,
            passed=passed,
            quality_score=quality_score,
            char_retention=round(char_retention, 3),
            structure_score=structure_score,
            issues=issues,
            action=action,
            suggested_fallback=route.fallback if action == ValidationAction.RETRY else None,
        )

    # ── baseline extraction ──────────────────────────────────────────────

    def _get_baseline_chars(self, pdf_path: Path) -> int:
        """Extract reference text via pdftotext for char count baseline."""
        try:
            result = subprocess.run(
                [self._pdftotext, "-raw", str(pdf_path), "-"],
                capture_output=True, text=True, timeout=30,
                encoding="utf-8", errors="replace",
            )
            text = result.stdout or ""
            return sum(1 for c in text if c.isprintable())
        except Exception:
            pass

        try:
            import pypdf
            reader = pypdf.PdfReader(str(pdf_path))
            text = "".join(
                (page.extract_text() or "") for page in reader.pages
            )
            return sum(1 for c in text if c.isprintable())
        except Exception:
            return 100  # fallback — assume non-empty

    # ── char retention ───────────────────────────────────────────────────

    @staticmethod
    def _calc_char_retention(md_chars: int, baseline_chars: int, text_layer: bool) -> float:
        if baseline_chars <= 0:
            return 1.0 if md_chars > 0 else 0.0
        ratio = md_chars / baseline_chars
        if not text_layer and ratio > 1.0:
            return 1.0  # OCR can over-extract
        return min(ratio, 1.0)

    # ── structure score ──────────────────────────────────────────────────

    @staticmethod
    def _calc_structure(md_path: Path, scout: ScoutReport) -> int:
        """Score markdown structure 0-5 based on heading, table, image, list presence."""
        if not md_path.exists():
            return 0
        content = md_path.read_text(encoding="utf-8", errors="replace")
        score = 5

        # Heading count
        headings = re.findall(r"^#{1,6}\s", content, re.MULTILINE)
        if len(headings) == 0:
            score -= 3
        elif len(headings) <= 2:
            score -= 1

        # Tables for financial documents
        table_count = len(re.findall(r"\|.*\|", content))
        if scout.doc_type.value == "FINANCIAL" and table_count == 0:
            score -= 2

        # Image references
        image_refs = len(re.findall(r"!\[.*?\]\(.*?\)", content))
        if scout.has_images and image_refs == 0:
            score -= 1

        # List markers
        lists = len(re.findall(r"^[\s]*[-*+]|\d+\.\s", content, re.MULTILINE))
        if lists == 0 and len(content.splitlines()) > 10:
            score -= 1

        return max(0, min(5, score))

    # ── readability ──────────────────────────────────────────────────────

    @staticmethod
    def _check_readability(md_path: Path) -> list[str]:
        """Detect word concatenation errors and character-level artifacts."""
        issues: list[str] = []
        if not md_path.exists():
            return issues
        content = md_path.read_text(encoding="utf-8", errors="replace")

        # Word concatenation: lowercase then uppercase without separator
        concat_pattern = re.compile(r"[a-z][A-Z][a-z]")
        concat_matches = concat_pattern.findall(content)
        total_words = len(content.split())
        if total_words > 0 and len(concat_matches) / total_words > 0.05:
            issues.append(f"WORD_CONCAT: {len(concat_matches)} concatenation errors detected")

        # Repeated characters (4+)
        repeat_pattern = re.compile(r"([a-zA-Z])\1{3,}")
        if repeat_pattern.search(content):
            issues.append("REPEATED_CHARS: character-level artifacts found")

        # Empty sections (heading with no text after)
        empty_sections = re.findall(r"^#{1,6}\s.*\n\s*\n(?=#{1,6}\s|\Z)", content, re.MULTILINE)
        if len(empty_sections) >= 2:
            issues.append("EMPTY_SECTIONS: headings with no content")

        return issues

    # ── decision ─────────────────────────────────────────────────────────

    @staticmethod
    def _decide_action(
        passed: bool,
        char_retention: float,
        structure_score: int,
        issues: list[str],
        fallback: ToolName,
    ) -> ValidationAction:
        if not passed and char_retention < 0.3:
            return ValidationAction.RETRY
        if not passed:
            return ValidationAction.RETRY
        if len(issues) > 3 and char_retention < 0.8:
            return ValidationAction.MANUAL_REVIEW
        return ValidationAction.ACCEPT
