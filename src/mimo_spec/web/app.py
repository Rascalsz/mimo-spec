"""FastAPI-based web UI for mimo-spec."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from ..config import ReasoningDepth, Settings, settings
from ..engine.reasoning import MiMoEngine
from ..extractors.route_extractor import RouteExtractor
from ..models import Framework
from ..validator.schema_validator import SchemaValidator


class GenerateRequest(BaseModel):
    """Request body for the generate endpoint."""
    codebase_path: str
    framework: str | None = None
    depth: str = "deep"
    model: str | None = None


class GenerateResponse(BaseModel):
    """Response from the generate endpoint."""
    spec: dict[str, Any]
    routes_found: int
    tokens_consumed: int
    errors: list[str]
    validation: dict[str, Any]


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    app = FastAPI(
        title="mimo-spec Web UI",
        description="AI-powered codebase-to-OpenAPI spec generator — Web Interface",
        version="0.1.0",
    )

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return _HTML_INDEX

    @app.post("/api/generate", response_model=GenerateResponse)
    async def generate_spec(req: GenerateRequest) -> GenerateResponse:
        """Generate an OpenAPI spec from a codebase path."""
        path = Path(req.codebase_path)
        if not path.is_dir():
            raise HTTPException(status_code=400, detail=f"Directory not found: {req.codebase_path}")

        # Build config
        config = Settings(
            reasoning_depth=ReasoningDepth(req.depth),
            model=req.model or settings.model,
            api_key=settings.api_key,
            base_url=settings.base_url,
        )

        # Scan
        fw = Framework(req.framework) if req.framework else None
        extractor = RouteExtractor(path, framework=fw)
        scan_result = extractor.extract()

        if not scan_result.routes:
            return GenerateResponse(
                spec={},
                routes_found=0,
                tokens_consumed=0,
                errors=["No routes found in codebase."],
                validation={"is_valid": False, "errors": ["No routes found"], "warnings": []},
            )

        # Analyze
        engine = MiMoEngine(config)
        analyses = await engine.analyze_codebase(scan_result)
        spec = await engine.assemble_spec(analyses, scan_result)

        # Validate
        validator = SchemaValidator()
        v_result = validator.validate(spec)

        errors = [a.error for a in analyses if a.error]

        return GenerateResponse(
            spec=spec,
            routes_found=len(scan_result.routes),
            tokens_consumed=engine.total_tokens_consumed,
            errors=errors,
            validation={
                "is_valid": v_result.is_valid,
                "errors": v_result.errors,
                "warnings": v_result.warnings,
            },
        )

    @app.post("/api/validate")
    async def validate_spec(spec: dict[str, Any]) -> JSONResponse:
        """Validate an existing OpenAPI spec."""
        validator = SchemaValidator()
        result = validator.validate(spec)
        return JSONResponse({
            "is_valid": result.is_valid,
            "errors": result.errors,
            "warnings": result.warnings,
        })

    return app


_HTML_INDEX = """\
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>mimo-spec — AI OpenAPI Generator</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', system-ui, sans-serif; background: #0d1117; color: #c9d1d9; }
        .container { max-width: 1200px; margin: 0 auto; padding: 2rem; }
        h1 { font-size: 2.5rem; background: linear-gradient(135deg, #58a6ff, #bc8cff); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 0.5rem; }
        .subtitle { color: #8b949e; margin-bottom: 2rem; }
        .form-group { margin-bottom: 1rem; }
        label { display: block; color: #8b949e; margin-bottom: 0.3rem; font-size: 0.9rem; }
        input, select { width: 100%; padding: 0.6rem; background: #161b22; border: 1px solid #30363d; border-radius: 6px; color: #c9d1d9; font-size: 1rem; }
        input:focus, select:focus { outline: none; border-color: #58a6ff; }
        .btn { background: linear-gradient(135deg, #238636, #2ea043); color: white; border: none; padding: 0.8rem 2rem; border-radius: 6px; font-size: 1.1rem; cursor: pointer; margin-top: 1rem; }
        .btn:hover { opacity: 0.9; }
        .btn:disabled { opacity: 0.5; cursor: not-allowed; }
        .result { margin-top: 2rem; background: #161b22; border: 1px solid #30363d; border-radius: 6px; padding: 1rem; max-height: 600px; overflow-y: auto; display: none; }
        .result pre { white-space: pre-wrap; font-size: 0.85rem; line-height: 1.5; }
        .stats { display: flex; gap: 2rem; margin-top: 1rem; }
        .stat { text-align: center; }
        .stat-value { font-size: 2rem; font-weight: bold; color: #58a6ff; }
        .stat-label { color: #8b949e; font-size: 0.8rem; }
        .spinner { display: none; margin-top: 1rem; }
        .spinner.active { display: block; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔮 mimo-spec</h1>
        <p class="subtitle">AI-powered codebase → OpenAPI 3.1 generator using Xiaomi MiMo</p>

        <div class="form-group">
            <label>Codebase Path (server-local absolute path)</label>
            <input type="text" id="codebasePath" placeholder="/path/to/your/project">
        </div>
        <div class="form-group">
            <label>Framework (auto-detect if blank)</label>
            <select id="framework">
                <option value="">Auto-detect</option>
                <option value="fastapi">FastAPI / Python</option>
                <option value="express">Express / Node.js</option>
                <option value="gin">Gin / Go</option>
            </select>
        </div>
        <div class="form-group">
            <label>Reasoning Depth</label>
            <select id="depth">
                <option value="deep" selected>Deep (~500K tokens, exhaustive)</option>
                <option value="balanced">Balanced (~200K tokens)</option>
                <option value="shallow">Shallow (~50K tokens)</option>
            </select>
        </div>

        <button class="btn" id="generateBtn" onclick="generate()">Generate Spec</button>
        <div class="spinner" id="spinner">⏳ Analyzing codebase with MiMo deep reasoning... (this may take several minutes)</div>

        <div class="stats" id="stats" style="display:none">
            <div class="stat"><div class="stat-value" id="statRoutes">0</div><div class="stat-label">Routes</div></div>
            <div class="stat"><div class="stat-value" id="statTokens">0</div><div class="stat-label">Tokens</div></div>
            <div class="stat"><div class="stat-value" id="statValid">—</div><div class="stat-label">Valid</div></div>
        </div>

        <div class="result" id="result">
            <pre id="specOutput"></pre>
        </div>
    </div>

    <script>
    async function generate() {
        const btn = document.getElementById('generateBtn');
        const spinner = document.getElementById('spinner');
        const result = document.getElementById('result');
        const stats = document.getElementById('stats');

        btn.disabled = true;
        spinner.classList.add('active');
        result.style.display = 'none';
        stats.style.display = 'none';

        try {
            const resp = await fetch('/api/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    codebase_path: document.getElementById('codebasePath').value,
                    framework: document.getElementById('framework').value || null,
                    depth: document.getElementById('depth').value,
                }),
            });
            const data = await resp.json();

            document.getElementById('statRoutes').textContent = data.routes_found;
            document.getElementById('statTokens').textContent = (data.tokens_consumed || 0).toLocaleString();
            document.getElementById('statValid').textContent = data.validation.is_valid ? '✅' : '❌';
            stats.style.display = 'flex';

            document.getElementById('specOutput').textContent = JSON.stringify(data.spec, null, 2);
            result.style.display = 'block';
        } catch (err) {
            document.getElementById('specOutput').textContent = 'Error: ' + err.message;
            result.style.display = 'block';
        } finally {
            btn.disabled = false;
            spinner.classList.remove('active');
        }
    }
    </script>
</body>
</html>
"""
