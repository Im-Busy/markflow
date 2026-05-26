"""Executor agent — runs the selected conversion tool with timeout and error handling.

Each tool is invoked via subprocess with a timeout calculated from page count.
Output is post-processed with YAML frontmatter and LF normalization.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from src.utils.models import AgentStatus, ExecutionReport, RouteDecision, ToolName


class Executor:
    """Execute a PDF-to-Markdown conversion tool."""

    def __init__(self, output_dir: Path | None = None) -> None:
        self._output_dir = output_dir or Path("outputs")

    def execute(
        self, pdf_path: Path, route: RouteDecision, timeout_sec: int | None = None
    ) -> ExecutionReport:
        """Run the selected conversion tool and return results."""
        if not pdf_path.exists():
            return self._error_report(route.tool, f"PDF_NOT_FOUND: {pdf_path}")

        self._output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self._output_dir / f"{pdf_path.stem}_{route.tool.value}.md"

        if timeout_sec is None:
            timeout_sec = 300  # default 5 min

        try:
            # Python API tools (no subprocess)
            if route.tool == ToolName.DOCLING:
                return self._execute_docling(pdf_path, output_path, timeout_sec)
            elif route.tool == ToolName.OPENDATALOADER:
                return self._execute_opendataloader(pdf_path, output_path, timeout_sec)
            elif route.tool == ToolName.PADDLEOCR:
                return self._execute_paddleocr(pdf_path, output_path, timeout_sec)

            cmd = self._build_command(pdf_path, output_path, route)
            logger.info(f"Running: {' '.join(cmd)}")
            start = datetime.now(tz=timezone.utc)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )

            elapsed = (datetime.now(tz=timezone.utc) - start).total_seconds()

            if result.returncode != 0:
                return ExecutionReport(
                    status=AgentStatus.ERROR,
                    tool=route.tool,
                    output_path=output_path,
                    char_count=0,
                    processing_time_sec=elapsed,
                    error=f"SUBPROCESS_ERROR: exit code {result.returncode}",
                    stderr_summary=result.stderr[-500:],
                    exit_code=result.returncode,
                )

            # MinerU output is in a subdirectory with method folder:
            #   <dir>/<stem>/auto/<stem>.md or <dir>/<stem>/<stem>.md
            if route.tool == ToolName.MINERU:
                stem_dir = self._output_dir / pdf_path.stem
                if stem_dir.exists():
                    md_files = list(stem_dir.glob("**/*.md"))
                    if md_files:
                        content = md_files[0].read_text(encoding="utf-8", errors="replace")
                        Executor._post_process_text(output_path, pdf_path, ToolName.MINERU, content)
                        import shutil
                        shutil.rmtree(stem_dir, ignore_errors=True)
            else:
                output_path = self._post_process(output_path, pdf_path, route.tool)

            char_count = self._count_chars(output_path)

            pages = max(self._estimate_pages(char_count), 1)
            pps = round(pages / max(elapsed, 0.001), 2)

            return ExecutionReport(
                status=AgentStatus.SUCCESS,
                tool=route.tool,
                output_path=output_path,
                char_count=char_count,
                processing_time_sec=round(elapsed, 2),
                actual_pps=pps,
                exit_code=0,
            )

        except subprocess.TimeoutExpired:
            return ExecutionReport(
                status=AgentStatus.TIMEOUT,
                tool=route.tool,
                output_path=output_path,
                char_count=self._count_chars(output_path),
                error=f"TIMEOUT: exceeded {timeout_sec}s",
            )

        except FileNotFoundError:
            return self._error_report(route.tool, f"TOOL_NOT_AVAILABLE: {route.tool.value}")

        except Exception as e:
            return self._error_report(route.tool, f"SUBROCESS_ERROR: {e}")

    # ── Python API executors ──────────────────────────────────────────

    @staticmethod
    def _execute_docling(
        pdf_path: Path, output_path: Path, timeout_sec: int
    ) -> ExecutionReport:
        """Run Docling via its Python API."""
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        start = datetime.now(tz=timezone.utc)

        try:
            result = converter.convert(str(pdf_path))
            md = result.document.export_to_markdown()
        except Exception as e:
            return ExecutionReport(
                status=AgentStatus.ERROR,
                tool=ToolName.DOCLING,
                output_path=output_path,
                error=f"DOCLING_ERROR: {e}",
            )

        elapsed = (datetime.now(tz=timezone.utc) - start).total_seconds()

        Executor._post_process_text(output_path, pdf_path, ToolName.DOCLING, md)
        char_count = Executor._count_chars(output_path)
        pages = max(Executor._estimate_pages(char_count), 1)
        pps = round(pages / max(elapsed, 0.001), 2)

        return ExecutionReport(
            status=AgentStatus.SUCCESS,
            tool=ToolName.DOCLING,
            output_path=output_path,
            char_count=char_count,
            processing_time_sec=round(elapsed, 2),
            actual_pps=pps,
            exit_code=0,
        )

    @staticmethod
    def _execute_opendataloader(
        pdf_path: Path, output_path: Path, timeout_sec: int
    ) -> ExecutionReport:
        """Run opendataloader-pdf via its Python API."""
        from opendataloader_pdf import convert as odl_convert

        start = datetime.now(tz=timezone.utc)

        try:
            odl_convert(str(pdf_path), output_dir=str(output_path.parent), format="markdown")
        except Exception as e:
            return ExecutionReport(
                status=AgentStatus.ERROR,
                tool=ToolName.OPENDATALOADER,
                output_path=output_path,
                error=f"OPENDATALOADER_ERROR: {e}",
            )

        elapsed = (datetime.now(tz=timezone.utc) - start).total_seconds()

        # opendataloader-pdf writes to <output_dir>/<stem>.md
        odl_output = output_path.parent / f"{pdf_path.stem}.md"
        if odl_output.exists():
            content = odl_output.read_text(encoding="utf-8", errors="replace")
            Executor._post_process_text(output_path, pdf_path, ToolName.OPENDATALOADER, content)
            odl_output.unlink()
        else:
            return ExecutionReport(
                status=AgentStatus.ERROR,
                tool=ToolName.OPENDATALOADER,
                output_path=output_path,
                error="OPENDATALOADER: no output produced",
            )

        char_count = Executor._count_chars(output_path)
        pages = max(Executor._estimate_pages(char_count), 1)
        pps = round(pages / max(elapsed, 0.001), 2)

        return ExecutionReport(
            status=AgentStatus.SUCCESS,
            tool=ToolName.OPENDATALOADER,
            output_path=output_path,
            char_count=char_count,
            processing_time_sec=round(elapsed, 2),
            actual_pps=pps,
            exit_code=0,
        )

    @staticmethod
    def _execute_paddleocr(
        pdf_path: Path, output_path: Path, timeout_sec: int
    ) -> ExecutionReport:
        """Run PaddleOCR via its Python API (OCR engine)."""
        import os

        os.environ["FLAGS_enable_pir_api"] = "0"
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

        start = datetime.now(tz=timezone.utc)

        try:
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(
                lang="en",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
            results = list(ocr.predict(str(pdf_path)))
            lines: list[str] = []
            for page_result in results:
                if isinstance(page_result, dict) and "rec_texts" in page_result:
                    for text in page_result["rec_texts"]:
                        lines.append(text)
                elif isinstance(page_result, dict) and "text" in page_result:
                    lines.append(page_result["text"])
                elif isinstance(page_result, str):
                    lines.append(page_result)
            md = "\n\n".join(lines)
        except Exception as e:
            return ExecutionReport(
                status=AgentStatus.ERROR,
                tool=ToolName.PADDLEOCR,
                output_path=output_path,
                error=f"PADDLEOCR_ERROR: {e}",
            )

        elapsed = (datetime.now(tz=timezone.utc) - start).total_seconds()

        Executor._post_process_text(output_path, pdf_path, ToolName.PADDLEOCR, md)
        char_count = Executor._count_chars(output_path)
        pages = max(Executor._estimate_pages(char_count), 1)
        pps = round(pages / max(elapsed, 0.001), 2)

        return ExecutionReport(
            status=AgentStatus.SUCCESS,
            tool=ToolName.PADDLEOCR,
            output_path=output_path,
            char_count=char_count,
            processing_time_sec=round(elapsed, 2),
            actual_pps=pps,
            exit_code=0,
        )

    # ── command construction ─────────────────────────────────────────────

    def _build_command(self, pdf_path: Path, output_path: Path, route: RouteDecision) -> list[str]:
        """Build the CLI command for a given tool."""
        tool = route.tool
        params = route.params
        pdf_str = str(pdf_path.resolve())
        out_str = str(output_path.resolve())

        if tool == ToolName.OPENDATALOADER:
            return ["echo", "opendataloader handled via Python API"]
        elif tool == ToolName.MARKITDOWN:
            return ["markitdown", pdf_str, "-o", out_str]
        elif tool == ToolName.DOCLING:
            return ["echo", "docling handled via Python API"]
        elif tool == ToolName.MARKER:
            return [
                "marker_single", pdf_str, "--output_format", "markdown",
                "--output_dir", str(output_path.parent),
            ]
        elif tool == ToolName.MINERU:
            lang = params.lang if params.lang else "en"
            cmd = [
                "mineru", "-p", pdf_str, "-o", str(self._output_dir.resolve()),
                "-b", "pipeline", "-l", lang,
            ]
            if not params.skip_formulas:
                cmd.extend(["-f", "true"])
            else:
                cmd.extend(["-f", "false"])
            if not params.skip_tables:
                cmd.extend(["-t", "true"])
            else:
                cmd.extend(["-t", "false"])
            if params.method != "auto":
                cmd.extend(["-m", params.method])
            return cmd
        elif tool == ToolName.PADDLEOCR:
            return ["echo", "paddleocr handled via Python API"]
        else:
            raise ValueError(f"Unknown tool: {tool}")

    # ── post-processing ──────────────────────────────────────────────────

    @staticmethod
    def _post_process(output_path: Path, pdf_path: Path, tool: ToolName) -> Path:
        """Add YAML frontmatter and normalize line endings."""
        if not output_path.exists():
            return output_path
        content = output_path.read_text(encoding="utf-8", errors="replace")
        Executor._post_process_text(output_path, pdf_path, tool, content)
        return output_path

    @staticmethod
    def _post_process_text(
        output_path: Path, pdf_path: Path, tool: ToolName, content: str
    ) -> None:
        """Write content with YAML frontmatter and LF normalization."""
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        frontmatter = (
            "---\n"
            f"source: {pdf_path.name}\n"
            f"tool: {tool.value}\n"
            f"date: {datetime.now(tz=timezone.utc).isoformat()}\n"
            "---\n\n"
        )
        output_path.write_text(frontmatter + content, encoding="utf-8")

    # ── helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _count_chars(path: Path) -> int:
        if not path.exists():
            return 0
        return len(path.read_text(encoding="utf-8", errors="replace"))

    @staticmethod
    def _estimate_pages(char_count: int) -> int:
        """Rough page count estimate from character count (~3000 chars/page)."""
        return max(1, char_count // 3000)

    @staticmethod
    def _error_report(tool: ToolName, error: str) -> ExecutionReport:
        return ExecutionReport(status=AgentStatus.ERROR, tool=tool, error=error, exit_code=-1)
