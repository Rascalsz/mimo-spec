"""Python/FastAPI scanner — AST-based route extraction."""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

from ..models import (
    BodyInfo,
    Framework,
    ParamInfo,
    ResponseInfo,
    RouteInfo,
    ScanResult,
)
from .base import BaseScanner


_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}

_FASTAPI_DECORATORS = {
    "app.get", "app.post", "app.put", "app.patch", "app.delete",
    "app.head", "app.options", "app.trace",
    "router.get", "router.post", "router.put", "router.patch", "router.delete",
    "router.head", "router.options", "router.trace",
}


class PythonScanner(BaseScanner):
    """Scans Python/FastAPI codebases using the built-in AST module."""

    framework = Framework.FASTAPI
    file_extensions = (".py",)

    def scan(self, root: Path) -> ScanResult:
        root = Path(root)
        routes: list[RouteInfo] = []
        errors: list[str] = []

        for path in self.discover_files(root):
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(path))
                file_routes = self._extract_routes(tree, source, path)
                routes.extend(file_routes)
            except SyntaxError as exc:
                errors.append(f"SyntaxError in {path}: {exc}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error scanning {path}: {exc}")

        return ScanResult(root=str(root), framework=self.framework, routes=routes, scan_errors=errors)

    def _extract_routes(self, tree: ast.Module, source: str, path: Path) -> list[RouteInfo]:
        """Walk AST and extract decorated route handlers."""
        routes: list[RouteInfo] = []
        source_lines = source.splitlines()

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            for decorator in node.decorator_list:
                route_info = self._parse_decorator(decorator)
                if route_info is None:
                    continue

                http_method, route_path, tags = route_info

                # Extract source code of the handler
                start = node.lineno - 1
                end = node.end_lineno or (start + 1)
                handler_source = "\n".join(source_lines[start:end])

                # Extract parameters from function signature
                params = self._extract_params(node)
                body = self._extract_body(node)
                responses = self._extract_responses(node)

                routes.append(RouteInfo(
                    path=route_path,
                    method=http_method.upper(),
                    function_name=node.name,
                    file_path=str(path),
                    line_number=node.lineno,
                    tags=tags,
                    params=params,
                    request_body=body,
                    responses=responses,
                    source_code=handler_source,
                    decorators=[ast.dump(d) for d in node.decorator_list],
                    auth_required=self._has_auth_dependency(node),
                ))

        return routes

    def _parse_decorator(self, decorator: ast.expr) -> tuple[str, str, list[str]] | None:
        """Parse @app.get("/path") or @router.post("/path", tags=[...])."""
        if not isinstance(decorator, ast.Call):
            return None

        func = decorator.func
        if isinstance(func, ast.Attribute):
            full_name = f"{self._get_name(func.value)}.{func.attr}"
        else:
            return None

        if full_name not in _FASTAPI_DECORATORS:
            return None

        method = func.attr
        if method not in _HTTP_METHODS:
            return None

        # First positional arg is the path
        route_path = "/"
        if decorator.args:
            first_arg = decorator.args[0]
            if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                route_path = first_arg.value

        # Extract tags keyword
        tags: list[str] = []
        for kw in decorator.keywords:
            if kw.arg == "tags" and isinstance(kw.value, ast.List):
                for elt in kw.value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        tags.append(elt.value)

        return method, route_path, tags

    def _extract_params(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ParamInfo]:
        """Extract path/query params from function signature annotations."""
        params: list[ParamInfo] = []
        for arg in node.args.args:
            if arg.arg in ("self", "cls"):
                continue
            annotation = self._annotation_to_str(arg.annotation)
            # Skip known body/dependency types
            if annotation and any(t in annotation for t in ("Body", "Depends", "Request", "Response")):
                continue
            if annotation and "Query" in annotation:
                params.append(ParamInfo(name=arg.arg, location="query", type_hint=annotation))
            elif annotation and "Header" in annotation:
                params.append(ParamInfo(name=arg.arg, location="header", type_hint=annotation))
            elif annotation and "Cookie" in annotation:
                params.append(ParamInfo(name=arg.arg, location="cookie", type_hint=annotation))
            elif annotation and "Path" in annotation:
                params.append(ParamInfo(name=arg.arg, location="path", type_hint=annotation))
            else:
                # Heuristic: if the param name appears in a path template, it's a path param
                params.append(ParamInfo(name=arg.arg, location="query", type_hint=annotation))
        return params

    def _extract_body(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> BodyInfo | None:
        """Detect request body from Pydantic model annotations."""
        for arg in node.args.args:
            annotation = self._annotation_to_str(arg.annotation)
            if annotation is None:
                continue
            # If annotation is a Pydantic model (not a primitive, not a dependency)
            if annotation and not any(
                t in annotation
                for t in ("str", "int", "float", "bool", "Query", "Path", "Header", "Cookie", "Depends")
            ):
                return BodyInfo(model_name=annotation)
        return None

    def _extract_responses(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ResponseInfo]:
        """Extract return type annotation as response hint."""
        responses: list[ResponseInfo] = []
        ret = self._annotation_to_str(getattr(node, "returns", None))
        if ret:
            responses.append(ResponseInfo(status_code=200, model_name=ret))
        return responses

    def _has_auth_dependency(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """Check if any parameter uses Depends() with auth-like names."""
        for arg in node.args.args:
            ann = self._annotation_to_str(arg.annotation)
            if ann and "Depends" in ann:
                if any(kw in ann.lower() for kw in ("auth", "current_user", "token", "credentials")):
                    return True
        return False

    @staticmethod
    def _get_name(node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return f"{PythonScanner._get_name(node.value)}.{node.attr}"
        return ""

    @staticmethod
    def _annotation_to_str(node: ast.expr | None) -> str | None:
        if node is None:
            return None
        return ast.unparse(node)
