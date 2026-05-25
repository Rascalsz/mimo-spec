"""Base scanner interface and framework auto-detection."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..models import Framework, ScanResult


class BaseScanner(ABC):
    """All concrete scanners walk a codebase root and produce a ScanResult."""

    framework: Framework = Framework.UNKNOWN
    file_extensions: tuple[str, ...] = ()

    EXCLUDED_DIRS = {
        ".git", ".venv", "venv", "node_modules", "__pycache__",
        "dist", "build", ".next", ".nuxt", "target", "vendor",
        ".pytest_cache", ".mypy_cache", ".ruff_cache",
    }

    def discover_files(self, root: Path) -> list[Path]:
        """Walk ``root`` and return every source file matching this scanner."""
        files: list[Path] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if any(part in self.EXCLUDED_DIRS for part in path.parts):
                continue
            if path.suffix in self.file_extensions:
                files.append(path)
        return files

    @abstractmethod
    def scan(self, root: Path) -> ScanResult:
        """Walk root, extract routes, return a ScanResult."""


# --------------------------------------------------------------------------- #
# Framework auto-detection                                                    #
# --------------------------------------------------------------------------- #

# Highest-confidence signals first
_DETECTION_SIGNALS: list[tuple[Framework, tuple[str, ...]]] = [
    (Framework.FASTAPI, ("from fastapi", "FastAPI(", "APIRouter(")),
    (Framework.EXPRESS, ("require('express')", 'require("express")', "from 'express'", 'from "express"')),
    (Framework.GIN,     ("github.com/gin-gonic/gin", "gin.Default()", "gin.New()")),
]


def detect_framework(root: Path) -> Framework:
    """Best-effort framework detection by scanning manifests + a few source files."""
    root = Path(root)

    # 1. Manifest-level checks (fast)
    pyproject = root / "pyproject.toml"
    requirements = root / "requirements.txt"
    package_json = root / "package.json"
    go_mod = root / "go.mod"

    try:
        if pyproject.exists() and "fastapi" in pyproject.read_text(errors="ignore").lower():
            return Framework.FASTAPI
        if requirements.exists() and "fastapi" in requirements.read_text(errors="ignore").lower():
            return Framework.FASTAPI
        if package_json.exists() and "express" in package_json.read_text(errors="ignore").lower():
            return Framework.EXPRESS
        if go_mod.exists() and "gin-gonic/gin" in go_mod.read_text(errors="ignore"):
            return Framework.GIN
    except OSError:
        pass

    # 2. Content-level scan of up to N candidate files
    candidates: list[Path] = []
    for ext in (".py", ".js", ".ts", ".mjs", ".go"):
        candidates.extend(list(root.rglob(f"*{ext}"))[:50])

    for path in candidates[:200]:
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for fw, signals in _DETECTION_SIGNALS:
            if any(sig in text for sig in signals):
                return fw

    return Framework.UNKNOWN
