"""Codebase scanners — discover source files & detect framework."""

from .base import BaseScanner, detect_framework
from .python_scanner import PythonScanner
from .node_scanner import NodeScanner
from .go_scanner import GoScanner

__all__ = [
    "BaseScanner",
    "PythonScanner",
    "NodeScanner",
    "GoScanner",
    "detect_framework",
    "get_scanner",
]


def get_scanner(framework):
    """Return a scanner instance for the given Framework enum."""
    from ..models import Framework

    mapping = {
        Framework.FASTAPI: PythonScanner,
        Framework.EXPRESS: NodeScanner,
        Framework.GIN: GoScanner,
    }
    cls = mapping.get(framework)
    if cls is None:
        raise ValueError(f"Unsupported framework: {framework}")
    return cls()
