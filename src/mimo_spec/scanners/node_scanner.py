"""Node.js / Express scanner — regex + heuristic route extraction."""

from __future__ import annotations

import re
from pathlib import Path

from ..models import Framework, ParamInfo, RouteInfo, ScanResult
from .base import BaseScanner


# Matches: app.get('/path', ...) or router.post("/path", ...)
_ROUTE_PATTERN = re.compile(
    r"""(?:app|router|server)\s*\.\s*"""
    r"""(get|post|put|patch|delete|head|options|all)\s*\(\s*"""
    r"""['"`]([^'"`]+)['"`]""",
    re.IGNORECASE,
)

# Matches: req.params.id, req.query.page, req.body.name
_PARAM_PATTERN = re.compile(r"req\.(params|query|body|headers)\.(\w+)")

# Matches: res.status(404).json(...)
_RESPONSE_STATUS_PATTERN = re.compile(r"res\.status\((\d{3})\)")

# Matches Express Router() declarations
_ROUTER_PREFIX_PATTERN = re.compile(
    r"""app\.use\s*\(\s*['"`]([^'"`]+)['"`]\s*,\s*(\w+)"""
)


class NodeScanner(BaseScanner):
    """Scans Express/Node.js codebases using regex heuristics."""

    framework = Framework.EXPRESS
    file_extensions = (".js", ".ts", ".mjs", ".cjs")

    def scan(self, root: Path) -> ScanResult:
        root = Path(root)
        routes: list[RouteInfo] = []
        errors: list[str] = []
        router_prefixes: dict[str, str] = {}

        files = self.discover_files(root)

        # First pass: find router prefix mappings
        for path in files:
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
                for match in _ROUTER_PREFIX_PATTERN.finditer(source):
                    prefix, router_name = match.groups()
                    router_prefixes[router_name] = prefix
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error reading {path}: {exc}")

        # Second pass: extract routes
        for path in files:
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
                file_routes = self._extract_routes(source, path, router_prefixes)
                routes.extend(file_routes)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error scanning {path}: {exc}")

        return ScanResult(root=str(root), framework=self.framework, routes=routes, scan_errors=errors)

    def _extract_routes(
        self, source: str, path: Path, prefixes: dict[str, str]
    ) -> list[RouteInfo]:
        routes: list[RouteInfo] = []
        lines = source.splitlines()

        for match in _ROUTE_PATTERN.finditer(source):
            method = match.group(1).upper()
            route_path = match.group(2)

            # Determine line number
            line_start = source[: match.start()].count("\n") + 1

            # Try to extract handler body (heuristic: next balanced braces)
            handler_source = self._extract_handler_body(source, match.end())

            # Extract params from handler body
            params = self._extract_params(handler_source, route_path)

            # Detect auth middleware
            auth_required = self._detect_auth(source, match.start())

            # Convert Express :param to OpenAPI {param}
            openapi_path = re.sub(r":(\w+)", r"{\1}", route_path)

            # Derive function name from context
            func_name = self._derive_function_name(source, match.start(), method, route_path)

            routes.append(RouteInfo(
                path=openapi_path,
                method=method if method != "ALL" else "GET",
                function_name=func_name,
                file_path=str(path),
                line_number=line_start,
                params=params,
                source_code=handler_source[:2000],  # cap for token budget
                auth_required=auth_required,
            ))

        return routes

    def _extract_handler_body(self, source: str, start_pos: int) -> str:
        """Extract the handler function body using brace counting."""
        brace_count = 0
        in_body = False
        body_start = start_pos
        body_end = start_pos

        for i in range(start_pos, min(start_pos + 5000, len(source))):
            ch = source[i]
            if ch == "{":
                if not in_body:
                    body_start = i
                    in_body = True
                brace_count += 1
            elif ch == "}":
                brace_count -= 1
                if in_body and brace_count == 0:
                    body_end = i + 1
                    break

        return source[body_start:body_end] if in_body else source[start_pos:start_pos + 500]

    def _extract_params(self, handler_source: str, route_path: str) -> list[ParamInfo]:
        """Extract parameters from handler body and route path."""
        params: list[ParamInfo] = []
        seen: set[str] = set()

        # Path params from :param syntax
        for match in re.finditer(r":(\w+)", route_path):
            name = match.group(1)
            if name not in seen:
                params.append(ParamInfo(name=name, location="path"))
                seen.add(name)

        # Params from req.params/query/body usage
        for match in _PARAM_PATTERN.finditer(handler_source):
            location_map = {"params": "path", "query": "query", "headers": "header", "body": "body"}
            location = location_map.get(match.group(1), "query")
            name = match.group(2)
            if name not in seen and location != "body":
                params.append(ParamInfo(name=name, location=location))
                seen.add(name)

        return params

    def _detect_auth(self, source: str, route_pos: int) -> bool:
        """Check if auth middleware is referenced near the route definition."""
        context = source[max(0, route_pos - 200):route_pos + 200]
        auth_signals = ("authenticate", "auth", "passport", "jwt", "verifyToken", "requireAuth")
        return any(sig.lower() in context.lower() for sig in auth_signals)

    def _derive_function_name(self, source: str, pos: int, method: str, path: str) -> str:
        """Try to derive a meaningful handler name."""
        # Look for preceding variable assignment or named function
        preceding = source[max(0, pos - 200):pos]
        func_match = re.search(r"(?:const|let|var|function)\s+(\w+)", preceding)
        if func_match:
            return func_match.group(1)
        # Fallback: method + path slug
        slug = re.sub(r"[^a-zA-Z0-9]", "_", path).strip("_")
        return f"{method.lower()}_{slug}"
