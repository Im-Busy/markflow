"""Configuration loader for tool paths, thresholds, and routing parameters."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Optional

from loguru import logger

from src.utils.models import DocType, ToolName

DEFAULT_CONFIG: dict = {
    "quality": {
        "min_char_retention_text_layer": 0.70,
        "min_char_retention_scanned": 0.40,
        "min_structure_score": 2,
        "max_retry_attempts": 1,
        "word_concat_error_threshold": 0.05,
    },
    "execution": {
        "timeout_per_page_sec": 60,
        "timeout_overhead_sec": 30,
        "memory_limit_mb": 4096,
    },
    "batch": {
        "max_scout_concurrency": 4,
        "max_exec_concurrency": 2,
        "group_by_tool": True,
        "memory_heavy_concurrency": 1,
    },
    "tools": {
        # Paths resolved at runtime via which/import
        "opendataloader-pdf": {"path": None, "pps": 6.73},
        "markitdown": {"path": None, "pps": 30.38},
        "docling": {"path": None, "pps": 3.44},
        "marker": {"path": None, "pps": 0.14},
        "mineru": {"path": None, "pps": 0.28},
        "paddleocr": {"path": None, "pps": 0.05},
    },
    "memory_heavy_tools": ["marker", "mineru", "paddleocr"],
    # MinerU CPU speed tuning environment variables (set before invoking mineru CLI):
    #   MINERU_INTRA_OP_NUM_THREADS: ONNX intra-op thread count (default: -1 auto)
    #   MINERU_INTER_OP_NUM_THREADS: ONNX inter-op thread count (default: -1 auto)
    #   MINERU_PDF_RENDER_THREADS: PDF render worker concurrency (default: 4)
    #   MINERU_PROCESSING_WINDOW_SIZE: sliding window for large docs (default: 64)
    #   MINERU_PDF_RENDER_TIMEOUT: render timeout in seconds (default: 300)
    #   MINERU_DEVICE_MODE: force device (cpu/cuda/mps/npu/etc), overrides auto-detect
}

# Tool speed estimates (pages per second) from the student comparison study
TOOL_PPS: dict[ToolName, float] = {
    ToolName.OPENDATALOADER: 6.73,
    ToolName.MARKITDOWN: 30.38,
    ToolName.DOCLING: 3.44,
    ToolName.MARKER: 0.14,
    ToolName.MINERU: 0.28,
    ToolName.PADDLEOCR: 0.05,
}

# Evidence-based routing table from the comparison study
# Platform caveats:
#   - Marker: requires GPU for practical throughput (~0.14 pps). Usable on CPU but very slow.
#   - PaddleOCR: broken on Windows (PaddlePaddle 3.3 PIR compiler bug). Functional on Linux/Mac.
ROUTING_TABLE: dict[DocType, dict[str, ToolName | list[str]]] = {
    DocType.ACADEMIC: {"primary": ToolName.DOCLING, "fallback": ToolName.MARKER},
    DocType.FINANCIAL: {"primary": ToolName.MARKER, "fallback": ToolName.DOCLING},
    DocType.SCANNED: {"primary": ToolName.MINERU, "fallback": ToolName.PADDLEOCR},
    DocType.SLIDES: {"primary": ToolName.MINERU, "fallback": ToolName.MARKITDOWN},
    DocType.GENERAL: {"primary": ToolName.MARKITDOWN, "fallback": ToolName.OPENDATALOADER},
}


class ProjectConfig:
    """Runtime configuration aggregated from defaults, config file, and env vars."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self._data = DEFAULT_CONFIG.copy()

        if config_path and config_path.exists():
            try:
                with open(config_path) as fh:
                    file_data = json.load(fh)
                self._deep_merge(self._data, file_data)
            except (json.JSONDecodeError, OSError) as e:
                logger.warning(f"Failed to load config {config_path}: {e}")

        self._detect_tool_paths()

    def _deep_merge(self, base: dict, override: dict) -> None:
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def _detect_tool_paths(self) -> None:
        """Auto-detect tool CLI paths."""
        tools = self._data["tools"]
        tool_binaries = {
            "opendataloader-pdf": "opendataloader",
            "markitdown": "markitdown",
            "docling": "docling",
            "marker": "marker",
            "mineru": "mineru",
            "paddleocr": "paddleocr",
        }
        for name, binary in tool_binaries.items():
            if name in tools and tools[name].get("path") is None:
                found = shutil.which(binary)
                if found:
                    tools[name]["path"] = found

    @property
    def quality(self) -> dict:
        return self._data["quality"]

    @property
    def execution(self) -> dict:
        return self._data["execution"]

    @property
    def batch(self) -> dict:
        return self._data["batch"]

    @property
    def tools(self) -> dict:
        return self._data["tools"]

    @property
    def memory_heavy_tools(self) -> set[str]:
        return set(self._data.get("memory_heavy_tools", []))

    def get_tool_path(self, tool: str) -> Optional[str]:
        return self._data["tools"].get(tool, {}).get("path")

    def get_tool_pps(self, tool: str) -> float:
        return self._data["tools"].get(tool, {}).get("pps", 1.0)

    def get_timeout_seconds(self, pages: int) -> int:
        return (
            pages * self.execution["timeout_per_page_sec"]
            + self.execution["timeout_overhead_sec"]
        )

    def get_char_retention_threshold(self, text_layer: bool) -> float:
        if text_layer:
            return self.quality["min_char_retention_text_layer"]
        return self.quality["min_char_retention_scanned"]

    def is_memory_heavy(self, tool: str) -> bool:
        return tool in self.memory_heavy_tools

    def get_exec_concurrency(self, tool: str) -> int:
        if self.is_memory_heavy(tool):
            return self.batch["memory_heavy_concurrency"]
        return self.batch["max_exec_concurrency"]
