"""Batch controller — orchestrates the full pipeline across multiple PDFs.

Phases:
1. Pre-scan: Run Scouter on all PDFs (parallel, max concurrency)
2. Routing: Run Router on all Scout reports
3. Execution: Group PDFs by tool, process sequentially per cluster
4. Validation: Run Validator on all outputs, retry failures
5. Report: Generate batch summary
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from loguru import logger
from tqdm import tqdm

from src.agents.executor import Executor
from src.agents.router import Router
from src.agents.scouter import Scouter
from src.agents.validator import Validator
from src.utils.config import ProjectConfig
from src.utils.models import BatchReport, ConversionResult, ValidationAction


class BatchController:
    """Orchestrate pipeline across multiple PDFs."""

    def __init__(self, config: ProjectConfig | None = None) -> None:
        self._config = config or ProjectConfig()
        self._scouter = Scouter()
        self._router = Router()
        self._executor = Executor()
        self._validator = Validator()

    def process_directory(
        self,
        pdf_dir: Path,
        max_scout_concurrency: int | None = None,
        group_by_tool: bool = True,
        retry_on_fail: bool = True,
    ) -> BatchReport:
        """Process all PDFs in a directory through the full pipeline."""
        if max_scout_concurrency is None:
            max_scout_concurrency = self._config.batch["max_scout_concurrency"]

        pdf_files = sorted(pdf_dir.glob("*.pdf"))
        if not pdf_files:
            logger.warning(f"No PDF files found in {pdf_dir}")
            return BatchReport()

        logger.info(f"Found {len(pdf_files)} PDFs in {pdf_dir}")
        start_time = time.time()

        # Phase 1: Pre-scan all PDFs in parallel
        logger.info("Phase 1: Scouting PDFs...")
        scout_results = self._scout_batch(pdf_files, max_scout_concurrency)

        # Phase 2: Route all scouted PDFs
        logger.info("Phase 2: Routing...")
        routed = {
            r.pdf_path: (r, self._router.route(r))
            for r in scout_results
            if r.status.value == "SUCCESS"
        }

        # Phase 3: Execute by tool cluster
        results: list[ConversionResult] = []
        if group_by_tool:
            results = self._execute_by_cluster(routed)
        else:
            results = self._execute_sequential(routed)

        # Phase 4: Validate all outputs
        logger.info("Phase 4: Validating outputs...")
        results = self._validate_all(results, retry_on_fail)

        elapsed = time.time() - start_time

        # Phase 5: Build report
        successful = sum(1 for r in results if r.success)
        retried = sum(1 for r in results if r.retry_execution is not None)
        failed = sum(1 for r in results if not r.success)
        avg_score: float = sum(
            r.validation.quality_score
            for r in results
            if r.validation is not None
        )
        if successful > 0:
            avg_score /= successful

        tool_usage: dict[str, int] = {}
        for r in results:
            if r.route:
                name = r.route.tool.value
                tool_usage[name] = tool_usage.get(name, 0) + 1

        report = BatchReport(
            total=len(pdf_files),
            successful=successful,
            retried=retried,
            failed=failed,
            tool_usage=tool_usage,
            avg_quality_score=round(avg_score, 1),
            total_time_sec=round(elapsed, 1),
            results=results,
        )

        logger.info(
            f"Batch complete: {successful}/{len(pdf_files)} success, "
            f"{retried} retried, {failed} failed, "
            f"avg quality {avg_score:.1f}/5.0, {elapsed:.1f}s"
        )
        return report

    # ── phase 1: scouting ────────────────────────────────────────────────

    def _scout_batch(self, pdf_files: list[Path], concurrency: int) -> list:
        results: dict[Path, object] = {}
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(self._scouter.scout, p): p for p in pdf_files}
            with tqdm(total=len(pdf_files), desc="Scouting") as pbar:
                for future in as_completed(futures):
                    pdf_path = futures[future]
                    try:
                        results[pdf_path] = future.result()
                    except Exception as e:
                        logger.error(f"Scout failed for {pdf_path}: {e}")
                    pbar.update(1)
        return [results[p] for p in pdf_files if p in results]

    # ── phase 3: execution ───────────────────────────────────────────────

    def _execute_by_cluster(self, routed: dict) -> list[ConversionResult]:
        """Group PDFs by tool and process each cluster sequentially."""
        clusters: dict[str, list[tuple[Path, tuple]]] = {}
        for pdf_path, (scout, route) in routed.items():
            tool = route.tool.value
            clusters.setdefault(tool, []).append((pdf_path, (scout, route)))

        results: list[ConversionResult] = []
        for tool, items in clusters.items():
            concurrency = self._config.get_exec_concurrency(tool)
            logger.info(f"Executing {len(items)} PDFs with {tool} (concurrency={concurrency})")
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                futures = {
                    pool.submit(self._run_single, pdf, scout, route): pdf
                    for pdf, (scout, route) in items
                }
                with tqdm(total=len(items), desc=f"  {tool}") as pbar:
                    for future in as_completed(futures):
                        try:
                            results.append(future.result())
                        except Exception as e:
                            logger.error(f"Execution failed: {e}")
                        pbar.update(1)
        return results

    def _execute_sequential(self, routed: dict) -> list[ConversionResult]:
        """Process PDFs sequentially (one at a time)."""
        results: list[ConversionResult] = []
        for pdf_path, (scout, route) in tqdm(routed.items(), desc="Executing"):
            try:
                results.append(self._run_single(pdf_path, scout, route))
            except Exception as e:
                logger.error(f"Execution failed for {pdf_path}: {e}")
        return results

    def _run_single(self, pdf_path: Path, scout, route) -> ConversionResult:
        """Run a single PDF through the full pipeline."""
        timeout = self._config.get_timeout_seconds(scout.pages)
        exec_report = self._executor.execute(pdf_path, route, timeout)
        result = ConversionResult(
            pdf_path=pdf_path,
            scout=scout,
            route=route,
            execution=exec_report,
            output_path=exec_report.output_path,
            success=exec_report.status.value == "SUCCESS",
        )
        return result

    # ── phase 4: validation ──────────────────────────────────────────────

    def _validate_all(
        self, results: list[ConversionResult], retry_on_fail: bool
    ) -> list[ConversionResult]:
        for result in tqdm(results, desc="Validating"):
            if not result.output_path or not result.output_path.exists():
                continue
            if result.scout is None or result.execution is None or result.route is None:
                continue

            validation = self._validator.validate(
                result.pdf_path,
                result.output_path,
                result.scout,
                result.execution,
                result.route,
            )
            result.validation = validation

            # Retry with fallback if enabled
            if (
                retry_on_fail
                and validation.action == ValidationAction.RETRY
                and validation.suggested_fallback
            ):
                logger.info(
                    f"Retrying {result.pdf_path.name} "
                    f"with {validation.suggested_fallback.value}"
                )
                fallback_route = result.route
                fallback_route.tool = validation.suggested_fallback
                retry_exec = self._executor.execute(
                    result.pdf_path,
                    fallback_route,
                    self._config.get_timeout_seconds(result.scout.pages),
                )
                result.retry_execution = retry_exec

                if retry_exec.output_path and retry_exec.output_path.exists():
                    retry_val = self._validator.validate(
                        result.pdf_path,
                        retry_exec.output_path,
                        result.scout,
                        retry_exec,
                        fallback_route,
                    )
                    result.retry_validation = retry_val
                    result.success = retry_val.passed
                    if retry_val.passed:
                        result.output_path = retry_exec.output_path
                        result.validation = retry_val

            result.success = result.success or (
                result.validation.passed if result.validation else False
            )

        return results
