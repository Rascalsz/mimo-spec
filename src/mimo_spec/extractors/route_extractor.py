"""Unified route extraction pipeline."""

from __future__ import annotations

from pathlib import Path

from ..models import Framework, RouteInfo, ScanResult
from ..scanners import detect_framework, get_scanner


class RouteExtractor:
    """High-level API: detect framework → scan → return normalized routes."""

    def __init__(self, root: str | Path, framework: Framework | None = None) -> None:
        self.root = Path(root).resolve()
        self.framework = framework or detect_framework(self.root)
        self._scanner = get_scanner(self.framework)

    def extract(self) -> ScanResult:
        """Run the full extraction pipeline."""
        return self._scanner.scan(self.root)

    @property
    def routes(self) -> list[RouteInfo]:
        """Convenience: extract and return just the routes."""
        return self.extract().routes
