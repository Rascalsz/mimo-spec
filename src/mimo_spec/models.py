"""Data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Framework(Enum):
    FASTAPI = "fastapi"
    EXPRESS = "express"
    GIN = "gin"
    UNKNOWN = "unknown"


@dataclass
class ParamInfo:
    """A single path/query/header/form parameter extracted from source."""

    name: str
    location: str  # path | query | header | cookie
    type_hint: str | None = None
    required: bool = True
    default: Any | None = None
    description: str | None = None


@dataclass
class BodyInfo:
    """Request body metadata."""

    content_type: str = "application/json"
    schema_ref: str | None = None
    model_name: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)
    required_fields: list[str] = field(default_factory=list)


@dataclass
class ResponseInfo:
    """Response metadata for one status code."""

    status_code: int = 200
    description: str = ""
    content_type: str = "application/json"
    schema_ref: str | None = None
    model_name: str | None = None


@dataclass
class RouteInfo:
    """Everything extracted from a single route handler."""

    path: str
    method: str  # GET, POST, …
    function_name: str
    file_path: str
    line_number: int
    summary: str | None = None
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    params: list[ParamInfo] = field(default_factory=list)
    request_body: BodyInfo | None = None
    responses: list[ResponseInfo] = field(default_factory=list)
    source_code: str = ""
    decorators: list[str] = field(default_factory=list)
    auth_required: bool = False
    middleware: list[str] = field(default_factory=list)


@dataclass
class HandlerAnalysis:
    """MiMo reasoning output for a single handler."""

    route: RouteInfo
    openapi_operation: dict[str, Any] = field(default_factory=dict)
    request_schemas: dict[str, Any] = field(default_factory=dict)
    response_schemas: dict[str, Any] = field(default_factory=dict)
    examples: dict[str, Any] = field(default_factory=dict)
    edge_cases: list[str] = field(default_factory=list)
    tokens_consumed: int = 0
    error: str | None = None


@dataclass
class ScanResult:
    """Complete output from scanning a codebase root."""

    root: str
    framework: Framework
    routes: list[RouteInfo] = field(default_factory=list)
    scan_errors: list[str] = field(default_factory=list)
