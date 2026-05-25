"""Go/Gin scanner — regex + heuristic route extraction."""

from __future__ import annotations

import re
from pathlib import Path

from ..models import Framework, ParamInfo, RouteInfo, ScanResult
from .base import BaseScanner


# Matches: r.GET("/path", handler) or group.POST("/path", handler)
_GIN_ROUTE_PATTERN = re.compile(
    r"""(\w+)\s*\.\s*(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s*\(\s*"""
    r"""['"`]([^'"`]+)['"`]\s*,\s*(\w+(?:\.\w+)?)""",
    re.IGNORECASE,
)

# Matches: c.Param("id"), c.Query("page"), c.GetHeader("Authorization")
_GIN_PARAM_PATTERN = re.compile(r'c\.(Param|Query|GetHeader|PostForm|DefaultQuery)\s*\(\s*"(\w+)"')

# Matches: c.JSON(200, ...) or c.AbortWithStatusJSON(401, ...)
_GIN_RESPONSE_PATTERN = re.compile(r'c\.(?:JSON|IndentedJSON|AbortWithStatusJSON)\s*\(\s*(\d+|http\.\w+)')

# Matches: group := r.Group("/api/v1")
_GIN_GROUP_PATTERN = re.compile(
    r"""(\w+)\s*:?=\s*(\w+)\.Group\s*\(\s*['"`]([^'"`]+)['"`]"""
)

# Matches func handler(c *gin.Context) { ... }
_GIN_FUNC_PATTERN = re.compile(
    r"""func\s+(\w+)\s*\(\s*\w+\s+\*gin\.Context\s*\)"""
)


class GoScanner(BaseScanner):
    """Scans Go/Gin codebases using regex heuristics."""

    framework = Framework.GIN
    file_extensions = (".go",)

    def scan(self, root: Path) -> ScanResult:
        root = Path(root)
        routes: list[RouteInfo] = []
        errors: list[str] = []

        files = self.discover_files(root)

        # Collect group prefixes
        group_prefixes: dict[str, str] = {}
        handler_sources: dict[str, str] = {}

        for path in files:
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")

                # Collect group definitions
                for match in _GIN_GROUP_PATTERN.finditer(source):
                    group_var, _, prefix = match.groups()
                    group_prefixes[group_var] = prefix

                # Collect handler function bodies
                for match in _GIN_FUNC_PATTERN.finditer(source):
                    func_name = match.group(1)
                    body = self._extract_func_body(source, match.end())
                    handler_sources[func_name] = body

            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error pre-scanning {path}: {exc}")

        # Extract routes
        for path in files:
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
                file_routes = self._extract_routes(source, path, group_prefixes, handler_sources)
                routes.extend(file_routes)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error scanning {path}: {exc}")

        return ScanResult(root=str(root), framework=self.framework, routes=routes, scan_errors=errors)

    def _extract_routes(
        self,
        source: str,
        path: Path,
        group_prefixes: dict[str, str],
        handler_sources: dict[str, str],
    ) -> list[RouteInfo]:
        routes: list[RouteInfo] = []

        for match in _GIN_ROUTE_PATTERN.finditer(source):
            receiver, method, route_path, handler_name = match.groups()
            method = method.upper()

            # Resolve group prefix
            prefix = group_prefixes.get(receiver, "")
            full_path = prefix.rstrip("/") + "/" + route_path.lstrip("/") if prefix else route_path

            # Convert Gin :param to OpenAPI {param}
            openapi_path = re.sub(r":(\w+)", r"{\1}", full_path)

            # Line number
            line_number = source[: match.start()].count("\n") + 1

            # Get handler source
            handler_source = handler_sources.get(handler_name.split(".")[-1], "")

            # Extract params from handler
            params = self._extract_params(handler_source, full_path)

            # Detect auth middleware
            auth_required = self._detect_auth(source, match.start(), receiver, group_prefixes)

            routes.append(RouteInfo(
                path=openapi_path,
                method=method,
                function_name=handler_name,
                file_path=str(path),
                line_number=line_number,
                params=params,
                source_code=handler_source[:2000],
                auth_required=auth_required,
            ))

        return routes

    def _extract_func_body(self, source: str, start_pos: int) -> str:
        """Extract Go function body using brace counting."""
        brace_count = 0
        in_body = False
        body_start = start_pos

        for i in range(start_pos, min(start_pos + 10000, len(source))):
            ch = source[i]
            if ch == "{":
                if not in_body:
                    body_start = i
                    in_body = True
                brace_count += 1
            elif ch == "}":
                brace_count -= 1
                if in_body and brace_count == 0:
                    return source[body_start:i + 1]

        return source[body_start:body_start + 1000]

    def _extract_params(self, handler_source: str, route_path: str) -> list[ParamInfo]:
        """Extract parameters from Gin handler body."""
        params: list[ParamInfo] = []
        seen: set[str] = set()

        # Path params from :param syntax
        for match in re.finditer(r":(\w+)", route_path):
            name = match.group(1)
            if name not in seen:
                params.append(ParamInfo(name=name, location="path"))
                seen.add(name)

        # Params from c.Param/Query/GetHeader usage
        location_map = {
            "Param": "path",
            "Query": "query",
            "DefaultQuery": "query",
            "GetHeader": "header",
            "PostForm": "body",
        }
        for match in _GIN_PARAM_PATTERN.finditer(handler_source):
            gin_method, name = match.groups()
            location = location_map.get(gin_method, "query")
            if name not in seen and location != "body":
                params.append(ParamInfo(name=name, location=location))
                seen.add(name)

        return params

    def _detect_auth(
        self, source: str, route_pos: int, receiver: str, group_prefixes: dict[str, str]
    ) -> bool:
        """Check if auth middleware is applied to the group or route."""
        context = source[max(0, route_pos - 500):route_pos + 100]
        auth_signals = ("AuthMiddleware", "JWTAuth", "TokenAuth", "RequireAuth", "authRequired")
        return any(sig in context for sig in auth_signals)
