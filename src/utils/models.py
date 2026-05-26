"""Pydantic models for agent input/output throughout the 4-agent pipeline.

Pipeline: Scouter → Router → Executor → Validator
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class DocType(str, Enum):
    ACADEMIC = "ACADEMIC"
    FINANCIAL = "FINANCIAL"
    SCANNED = "SCANNED"
    SLIDES = "SLIDES"
    GENERAL = "GENERAL"


class ToolName(str, Enum):
    OPENDATALOADER = "opendataloader-pdf"
    MARKITDOWN = "markitdown"
    DOCLING = "docling"
    MARKER = "marker"
    MINERU = "mineru"
    PADDLEOCR = "paddleocr"


class AgentStatus(str, Enum):
    SUCCESS = "SUCCESS"
    ERROR = "ERROR"
    TIMEOUT = "TIMEOUT"
    SKIP = "SKIP"


class ValidationAction(str, Enum):
    ACCEPT = "ACCEPT"
    RETRY = "RETRY"
    MANUAL_REVIEW = "MANUAL_REVIEW"


# ── Scouter ──────────────────────────────────────────────────────────────────


class ScoutReport(BaseModel):
    """Output from the Scouter agent — PDF metadata and classification."""

    status: AgentStatus
    pdf_path: Path
    text_layer: bool = Field(description="Whether PDF has a selectable text layer")
    doc_type: DocType = Field(description="Document classification category")
    complexity: int = Field(ge=1, le=5, description="Complexity score 1-5")
    pages: int = Field(ge=0)
    has_images: bool
    file_size_kb: int = Field(ge=0)
    text_sample: str = Field(default="", description="First ~100 chars of extracted text")
    error: Optional[str] = None

    @property
    def is_scanned(self) -> bool:
        return self.doc_type == DocType.SCANNED


# ── Router ───────────────────────────────────────────────────────────────────


class ToolParams(BaseModel):
    """Execution parameters for a specific conversion tool."""

    mode: str = "default"
    preserve_formulas: bool = False
    column_mode: str = "auto"
    table_mode: str = "strict"
    merge_cells: bool = True
    extract_images: bool = False
    lang: str = "en"
    fast: bool = False
    skip_formulas: bool = Field(
        default=False,
        description=(
            "MinerU only: skip formula recognition to save ~13s/page "
            "(off by default to preserve content)"
        ),
    )
    skip_tables: bool = Field(
        default=False,
        description=(
            "MinerU only: skip table detection to reduce overhead "
            "(off by default to preserve content)"
        ),
    )
    method: str = Field(
        default="auto",
        description=(
            "MinerU pipeline method: auto, txt (text extraction only, fastest), "
            "or ocr (full OCR)"
        ),
    )


class RouteDecision(BaseModel):
    """Output from the Router agent — selected tool and execution plan."""

    status: AgentStatus
    tool: ToolName
    reason: str
    params: ToolParams = Field(default_factory=ToolParams)
    fallback: ToolName
    expected_pps: float = Field(ge=0.0)
    estimated_time_sec: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)
    error: Optional[str] = None


# ── Executor ─────────────────────────────────────────────────────────────────


class ExecutionReport(BaseModel):
    """Output from the Executor agent — conversion result and metrics."""

    status: AgentStatus
    tool: ToolName
    output_path: Optional[Path] = None
    char_count: int = Field(default=0, ge=0)
    processing_time_sec: float = Field(default=0.0, ge=0.0)
    actual_pps: float = Field(default=0.0, ge=0.0)
    error: Optional[str] = None
    stderr_summary: str = Field(default="")
    exit_code: int = Field(default=-1)


# ── Validator ────────────────────────────────────────────────────────────────


class ValidationReport(BaseModel):
    """Output from the Validator agent — quality assessment and decision."""

    status: AgentStatus
    passed: bool
    quality_score: float = Field(default=0.0, ge=0.0, le=5.0)
    char_retention: float = Field(default=0.0, ge=0.0)
    structure_score: int = Field(default=0, ge=0, le=5)
    issues: list[str] = Field(default_factory=list)
    action: ValidationAction = ValidationAction.ACCEPT
    suggested_fallback: Optional[ToolName] = None
    error: Optional[str] = None


# ── Pipeline Result ──────────────────────────────────────────────────────────


class ConversionResult(BaseModel):
    """Aggregate result for a single PDF through the full pipeline."""

    pdf_path: Path
    output_path: Optional[Path] = None
    scout: Optional[ScoutReport] = None
    route: Optional[RouteDecision] = None
    execution: Optional[ExecutionReport] = None
    validation: Optional[ValidationReport] = None
    retry_execution: Optional[ExecutionReport] = None
    retry_validation: Optional[ValidationReport] = None
    success: bool = False


class BatchReport(BaseModel):
    """Summary report for batch processing."""

    total: int = 0
    successful: int = 0
    retried: int = 0
    failed: int = 0
    tool_usage: dict[str, int] = Field(default_factory=dict)
    avg_quality_score: float = 0.0
    total_time_sec: float = 0.0
    results: list[ConversionResult] = Field(default_factory=list)
