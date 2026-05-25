"""MiMo reasoning engine — sends handler code to MiMo for deep analysis."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI

from ..config import ReasoningDepth, Settings, settings
from ..models import HandlerAnalysis, RouteInfo, ScanResult
from .prompts import BATCH_SUMMARY_PROMPT, HANDLER_ANALYSIS_PROMPT, SYSTEM_PROMPT


class MiMoEngine:
    """Orchestrates MiMo API calls to analyze route handlers and assemble OpenAPI specs.

    Each handler analysis is a multi-turn reasoning trace consuming 5K-20K tokens.
    A full codebase with 30-50 routes at 'deep' depth consumes 200K-500K tokens total.
    """

    def __init__(self, config: Settings | None = None) -> None:
        self.config = config or settings
        self.config.validate()
        self.client = AsyncOpenAI(
            api_key=self.config.api_key,
            base_url=self.config.base_url,
        )
        self._total_tokens: int = 0
        self._trace_dir = self.config.trace_dir

    @property
    def total_tokens_consumed(self) -> int:
        return self._total_tokens

    async def analyze_route(self, route: RouteInfo) -> HandlerAnalysis:
        """Send a single handler to MiMo for deep reasoning analysis."""
        prompt = HANDLER_ANALYSIS_PROMPT.format(
            framework=route.file_path.split(".")[-1],
            path=route.path,
            method=route.method,
            function_name=route.function_name,
            file_path=route.file_path,
            line_number=route.line_number,
            auth_required=route.auth_required,
            source_code=route.source_code,
            params_json=json.dumps([
                {"name": p.name, "in": p.location, "type": p.type_hint}
                for p in route.params
            ]),
            body_hint=route.request_body.model_name if route.request_body else "None",
            response_hints=json.dumps([
                {"status": r.status_code, "model": r.model_name}
                for r in route.responses
            ]),
        )

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        # Adjust max_tokens based on reasoning depth
        max_tokens = self._get_max_tokens()

        try:
            response = await self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=0.1,
                response_format={"type": "json_object"},
            )

            content = response.choices[0].message.content or "{}"
            usage = response.usage
            tokens_used = (usage.total_tokens if usage else 0)
            self._total_tokens += tokens_used

            # Trace logging
            if self._trace_dir:
                self._write_trace(route, messages, content, tokens_used)

            # Parse response
            parsed = json.loads(content)
            return HandlerAnalysis(
                route=route,
                openapi_operation=parsed.get("operation", {}),
                request_schemas=parsed.get("schemas", {}),
                response_schemas={},
                examples=parsed.get("examples", {}),
                edge_cases=parsed.get("edge_cases", []),
                tokens_consumed=tokens_used,
            )

        except Exception as exc:  # noqa: BLE001
            return HandlerAnalysis(
                route=route,
                error=f"MiMo API error: {exc}",
            )

    async def analyze_codebase(self, scan_result: ScanResult) -> list[HandlerAnalysis]:
        """Analyze all routes with controlled concurrency."""
        semaphore = asyncio.Semaphore(self.config.max_concurrency)

        async def _bounded_analyze(route: RouteInfo) -> HandlerAnalysis:
            async with semaphore:
                return await self.analyze_route(route)

        tasks = [_bounded_analyze(route) for route in scan_result.routes]
        results = await asyncio.gather(*tasks)
        return list(results)

    async def assemble_spec(
        self,
        analyses: list[HandlerAnalysis],
        scan_result: ScanResult,
    ) -> dict[str, Any]:
        """Final MiMo call to merge all operations into a complete OpenAPI 3.1 document."""
        # Build operations summary
        operations_summary = []
        all_schemas: dict[str, Any] = {}

        for analysis in analyses:
            if analysis.error:
                continue
            operations_summary.append({
                "path": analysis.route.path,
                "method": analysis.route.method,
                "operationId": analysis.route.function_name,
            })
            all_schemas.update(analysis.request_schemas)

        prompt = BATCH_SUMMARY_PROMPT.format(
            route_count=len(scan_result.routes),
            framework=scan_result.framework.value,
            operations_summary=json.dumps(operations_summary, indent=2),
        )

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                max_tokens=16384,
                temperature=0.1,
                response_format={"type": "json_object"},
            )

            content = response.choices[0].message.content or "{}"
            usage = response.usage
            self._total_tokens += (usage.total_tokens if usage else 0)

            spec = json.loads(content)

        except Exception:  # noqa: BLE001
            # Fallback: assemble locally without final MiMo pass
            spec = self._local_assemble(analyses, scan_result)

        # Ensure required OpenAPI fields
        spec.setdefault("openapi", "3.1.0")
        spec.setdefault("info", {"title": "Generated API", "version": "1.0.0"})
        spec.setdefault("paths", {})

        # Inject individual operation results
        for analysis in analyses:
            if analysis.error or not analysis.openapi_operation:
                continue
            path = analysis.route.path
            method = analysis.route.method.lower()
            spec["paths"].setdefault(path, {})
            spec["paths"][path][method] = analysis.openapi_operation

        # Merge schemas
        if all_schemas:
            spec.setdefault("components", {})
            spec["components"].setdefault("schemas", {})
            spec["components"]["schemas"].update(all_schemas)

        return spec

    def _local_assemble(
        self, analyses: list[HandlerAnalysis], scan_result: ScanResult
    ) -> dict[str, Any]:
        """Fallback local assembly without a final MiMo call."""
        paths: dict[str, Any] = {}
        schemas: dict[str, Any] = {}

        for analysis in analyses:
            if analysis.error:
                continue
            path = analysis.route.path
            method = analysis.route.method.lower()
            paths.setdefault(path, {})
            paths[path][method] = analysis.openapi_operation
            schemas.update(analysis.request_schemas)

        return {
            "openapi": "3.1.0",
            "info": {"title": "Generated API", "version": "1.0.0"},
            "paths": paths,
            "components": {"schemas": schemas} if schemas else {},
        }

    def _get_max_tokens(self) -> int:
        """Return max_tokens budget per handler based on reasoning depth."""
        depth_map = {
            ReasoningDepth.SHALLOW: 2048,
            ReasoningDepth.BALANCED: 8192,
            ReasoningDepth.DEEP: 16384,
        }
        return depth_map.get(self.config.reasoning_depth, 8192)

    def _write_trace(
        self,
        route: RouteInfo,
        messages: list[dict[str, str]],
        response: str,
        tokens: int,
    ) -> None:
        """Write prompt/response trace to disk for auditing."""
        if not self._trace_dir:
            return
        trace_path = Path(self._trace_dir)
        trace_path.mkdir(parents=True, exist_ok=True)

        timestamp = int(time.time() * 1000)
        filename = f"{timestamp}_{route.method}_{route.function_name}.json"
        trace_file = trace_path / filename

        trace_data = {
            "route": {"path": route.path, "method": route.method, "function": route.function_name},
            "messages": messages,
            "response": response,
            "tokens_consumed": tokens,
            "model": self.config.model,
        }

        trace_file.write_text(json.dumps(trace_data, indent=2))
