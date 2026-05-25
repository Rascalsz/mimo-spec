# 🔮 mimo-spec

<p align="center">
  <strong>AI-Powered Codebase → OpenAPI 3.1 Spec Generator</strong>
  <br/>
  <em>Using Xiaomi MiMo Deep Reasoning (200K–500K tokens per analysis)</em>
</p>

<p align="center">
  <a href="https://github.com/Rascalsz/mimo-spec/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10+-blue.svg" alt="Python 3.10+"></a>
  <a href="https://github.com/Rascalsz/mimo-spec"><img src="https://img.shields.io/badge/version-0.1.0-green.svg" alt="Version 0.1.0"></a>
  <a href="https://spec.openapis.org/oas/latest.html"><img src="https://img.shields.io/badge/OpenAPI-3.1.0-brightgreen.svg" alt="OpenAPI 3.1.0"></a>
  <a href="https://api.xiaomimimo.com"><img src="https://img.shields.io/badge/AI-MiMo-orange.svg" alt="Powered by MiMo"></a>
</p>

---

## What is mimo-spec?

**mimo-spec** takes your existing codebase — whether it's **FastAPI (Python)**, **Express (Node.js)**, or **Gin (Go)** — scans every route handler, and sends each one through **Xiaomi MiMo's deep reasoning engine** to produce a comprehensive, production-quality OpenAPI 3.1 specification.

Unlike simple AST-based doc generators, mimo-spec uses MiMo to **think deeply** about each handler:

- 🧠 **Infer request/response schemas** — even when types are implicit or missing
- 🔍 **Enumerate error paths** — 404, 422, 401, 409, rate limits, edge cases
- 📝 **Generate realistic examples** — not just `string` placeholders
- 🔗 **Resolve cross-handler dependencies** — shared models, auth flows, pagination patterns
- ⚡ **Reason about code semantics** — not just regex matching

> **💡 Token Budget:** Each full codebase analysis consumes **200K–500K MiMo reasoning tokens** depending on the depth setting. A typical 30-route API generates ~350K tokens of deep reasoning traces across all handler analyses.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Multi-Framework** | Auto-detects and scans FastAPI, Express, and Gin codebases |
| **AST-Based Python** | Uses Python's `ast` module for precise FastAPI/Flask route extraction |
| **Regex+Heuristic** | Smart pattern matching for Express and Gin with context awareness |
| **MiMo Deep Reasoning** | Each handler gets a multi-turn reasoning trace with MiMo-V2.5-Pro |
| **OpenAPI 3.1.0** | Output conforms to the latest OpenAPI 3.1 specification |
| **Schema Validation** | Built-in validator checks the generated spec for correctness |
| **CLI Interface** | Full-featured `click`-based CLI with `rich` progress display |
| **Web UI** | Optional FastAPI-based web interface for visual spec generation |
| **Token Tracking** | Real-time reporting of MiMo tokens consumed per run |
| **Trace Logging** | Optionally save every prompt/response pair to disk for auditing |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **A Xiaomi MiMo API key** — sign up at [api.xiaomimimo.com](https://api.xiaomimimo.com)

### Installation

```bash
# Clone the repository
git clone https://github.com/Rascalsz/mimo-spec.git
cd mimo-spec

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install in editable mode with dev dependencies
pip install -e ".[dev]"

# Configure your API key
cp .env.example .env
# Edit .env and add your MIMO_API_KEY
```

### Generate a Spec

```bash
# Auto-detect framework, generate with deep reasoning
mimo-spec generate /path/to/your/project -o openapi.json

# Specify framework and reasoning depth explicitly
mimo-spec generate ./my-fastapi-app -o api-spec.yaml -f yaml --depth balanced --framework fastapi

# Dry-run: scan routes without calling MiMo (free!)
mimo-spec generate ./my-app --dry-run

# Validate an existing spec
mimo-spec validate existing-spec.json

# Launch the web UI
mimo-spec web --port 9000
```

---

## 📖 Usage Guide

### CLI Commands

#### `mimo-spec generate`

Generate an OpenAPI spec from a codebase:

```bash
mimo-spec generate SOURCE_DIR [OPTIONS]

Options:
  -o, --output TEXT      Output file path (default: openapi-spec.json)
  -f, --format [json|yaml] Output format (default: json)
  --framework [fastapi|express|gin|auto]  Override auto-detection
  --depth [shallow|balanced|deep]         Reasoning depth (default: deep)
  --model TEXT           MiMo model override
  --validate / --no-validate  Validate output (default: --validate)
  --dry-run              Scan only, no MiMo API calls
```

#### `mimo-spec validate`

Validate an existing OpenAPI spec file:

```bash
mimo-spec validate spec.json
mimo-spec validate spec.yaml
```

#### `mimo-spec web`

Launch the optional web UI:

```bash
mimo-spec web --host 0.0.0.0 --port 8765
```

Then open `http://localhost:8765` in your browser.

### Reasoning Depths

| Depth | Tokens/Run | What You Get |
|-------|-----------|--------------|
| `shallow` | ~50K | Route summaries, basic types, primary responses |
| `balanced` | ~200K | Full request/response models with examples |
| `deep` | **~500K** | Exhaustive edge cases, error paths, auth flows, pagination patterns |

> **Recommendation:** Use `deep` for production specs. The extra tokens translate directly into more accurate documentation and fewer surprises for API consumers.

---

## 🏗️ Architecture

```
mimo-spec/
├── src/mimo_spec/
│   ├── __init__.py              # Package version
│   ├── config.py                # Settings from env / .env
│   ├── models.py                # Shared data models (RouteInfo, HandlerAnalysis, etc.)
│   ├── cli.py                   # Click CLI entry point
│   │
│   ├── scanners/                # Framework-specific codebase scanners
│   │   ├── base.py              # BaseScanner ABC + framework auto-detection
│   │   ├── python_scanner.py    # AST-based FastAPI/Flask route extraction
│   │   ├── node_scanner.py      # Regex+heuristic Express scanner
│   │   └── go_scanner.py        # Regex+heuristic Gin scanner
│   │
│   ├── extractors/              # High-level extraction pipeline
│   │   └── route_extractor.py   # detect framework → scan → normalize
│   │
│   ├── engine/                  # MiMo reasoning engine
│   │   ├── prompts.py           # System/user prompt templates
│   │   └── reasoning.py         # MiMoEngine: async API calls, concurrency, tracing
│   │
│   ├── validator/               # OpenAPI spec validation
│   │   └── schema_validator.py  # JSON Schema + custom structural checks
│   │
│   └── web/                     # Optional web UI
│       └── app.py               # FastAPI app with HTML frontend
│
├── tests/                       # pytest test suite
├── examples/                    # Example generated specs
├── pyproject.toml               # Build config, dependencies, CLI entry point
├── .env.example                 # Environment variable template
├── .gitignore
├── LICENSE                      # MIT
└── README.md                    # This file
```

### Pipeline Flow

```
Source Code ──→ [Framework Detection]
                       │
                       ▼
              [Route Scanner/Extractor]
              (AST for Python, regex for JS/Go)
                       │
                       ▼
              [Route Normalization]
              (RouteInfo objects with metadata)
                       │
                       ▼
              ┌──── Per Handler ────┐
              │                     │
              ▼                     ▼
     [MiMo Deep Reasoning]   [MiMo Deep Reasoning]
     Prompt: source code +    (parallel, bounded
      static analysis hints    concurrency)
              │                     │
              ▼                     ▼
     [HandlerAnalysis]       [HandlerAnalysis]
     - operation object      - schemas
     - examples              - edge cases
              │                     │
              └──── Merge ──────────┘
                       │
                       ▼
              [MiMo Assembly Pass]
              Merge operations + dedupe schemas
                       │
                       ▼
              [OpenAPI 3.1 Validator]
                       │
                       ▼
              ┌───────────────┐
              │  .json / .yaml │
              └───────────────┘
```

### MiMo API Integration

mimo-spec uses the **OpenAI-compatible** MiMo API:

- **Endpoint:** `https://api.xiaomimimo.com/v1`
- **Models:** `MiMo-V2.5-Pro` (recommended for deep reasoning), `MiMo-V2.5`, `MiMo-V2-Flash`
- **Features:** JSON mode, async parallel calls, configurable concurrency
- **Token budget per handler:** 5K–20K tokens depending on code complexity and depth setting

The engine makes **one API call per route handler** plus **one assembly call** to merge everything. A 40-route project at `deep` depth generates:
- 40 × ~8K tokens = ~320K handler analysis tokens
- 1 × ~30K tokens = ~30K assembly tokens
- **Total: ~350K tokens**

---

## 📋 Example Output

Here's what mimo-spec generates from a simple FastAPI pet store:

```json
{
  "openapi": "3.1.0",
  "info": {
    "title": "Pet Store API",
    "version": "1.0.0",
    "description": "A sample Pet Store API generated by mimo-spec"
  },
  "paths": {
    "/pets": {
      "get": {
        "operationId": "listPets",
        "summary": "List all pets",
        "parameters": [
          {
            "name": "species",
            "in": "query",
            "schema": {
              "type": "string",
              "enum": ["dog", "cat", "bird", "fish", "reptile"]
            }
          },
          {
            "name": "page",
            "in": "query",
            "schema": { "type": "integer", "minimum": 1, "default": 1 }
          }
        ],
        "responses": {
          "200": {
            "description": "Paginated list of pets",
            "content": {
              "application/json": {
                "schema": {
                  "type": "object",
                  "properties": {
                    "items": {
                      "type": "array",
                      "items": { "$ref": "#/components/schemas/Pet" }
                    },
                    "total": { "type": "integer" },
                    "page": { "type": "integer" }
                  }
                },
                "example": {
                  "items": [
                    {
                      "id": 1,
                      "name": "Buddy",
                      "species": "dog",
                      "age_months": 24,
                      "adopted": false
                    }
                  ],
                  "total": 42,
                  "page": 1
                }
              }
            }
          },
          "422": {
            "description": "Validation error — invalid query parameters"
          }
        }
      },
      "post": {
        "operationId": "createPet",
        "summary": "Create a new pet",
        "security": [{ "bearerAuth": [] }],
        "requestBody": {
          "required": true,
          "content": {
            "application/json": {
              "schema": { "$ref": "#/components/schemas/PetCreate" }
            }
          }
        },
        "responses": {
          "201": { "description": "Pet created successfully" },
          "401": { "description": "Authentication required" },
          "409": { "description": "Conflict — pet with same microchip ID exists" },
          "422": { "description": "Validation error" }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "Pet": {
        "type": "object",
        "required": ["id", "name", "species", "adopted"],
        "properties": {
          "id": { "type": "integer" },
          "name": { "type": "string", "maxLength": 100 },
          "species": {
            "type": "string",
            "enum": ["dog", "cat", "bird", "fish", "reptile"]
          },
          "age_months": { "type": "integer", "minimum": 0 },
          "adopted": { "type": "boolean" }
        }
      },
      "PetCreate": {
        "type": "object",
        "required": ["name", "species"],
        "properties": {
          "name": { "type": "string", "minLength": 1 },
          "species": { "type": "string" },
          "microchip_id": { "type": "string" }
        }
      }
    },
    "securitySchemes": {
      "bearerAuth": {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT"
      }
    }
  }
}
```

> 📄 See the full example at [`examples/petstore-generated.json`](examples/petstore-generated.json)

---

## ⚙️ Configuration

All settings can be configured via environment variables or `.env` file:

| Variable | Default | Description |
|----------|---------|-------------|
| `MIMO_API_KEY` | *(required)* | Your Xiaomi MiMo API key |
| `MIMO_BASE_URL` | `https://api.xiaomimimo.com/v1` | MiMo API endpoint |
| `MIMO_MODEL` | `MiMo-V2.5-Pro` | Model to use for reasoning |
| `MIMO_REASONING_DEPTH` | `deep` | `shallow`, `balanced`, or `deep` |
| `MIMO_MAX_CONCURRENCY` | `4` | Parallel handler analyses |
| `MIMO_TRACE_DIR` | *(empty)* | Directory for prompt/response traces |
| `MIMO_WEB_HOST` | `127.0.0.1` | Web UI bind address |
| `MIMO_WEB_PORT` | `8765` | Web UI port |

---

## 🧪 Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=mimo_spec --cov-report=term-missing

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

---

## 🤝 Contributing

Contributions are welcome! Here's how:

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes with tests
4. Run `pytest` and `ruff check`
5. Open a pull request

### Adding a New Framework Scanner

1. Create `src/mimo_spec/scanners/my_scanner.py` extending `BaseScanner`
2. Implement `scan(root: Path) -> ScanResult`
3. Register in `scanners/__init__.py` and `models.Framework`
4. Add detection signals to `base.py`
5. Add tests in `tests/test_my_scanner.py`

---

## 📊 Token Usage Reference

| Codebase Size | Routes | Deep Analysis | Balanced | Shallow |
|--------------|--------|---------------|----------|---------|
| Small (1K LOC) | ~10 | ~200K tokens | ~100K | ~50K |
| Medium (5K LOC) | ~30 | ~350K tokens | ~200K | ~80K |
| Large (20K LOC) | ~80 | ~500K tokens | ~300K | ~150K |
| Enterprise (50K+ LOC) | ~200 | ~500K tokens* | ~300K* | ~150K* |

\* Capped at model context window. Results may vary based on handler complexity.

---

## 📜 License

[MIT](LICENSE) — Copyright (c) 2026 Rascalsz

---

<p align="center">
  <em>Built with 🧠 <a href="https://api.xiaomimimo.com">Xiaomi MiMo</a> — the reasoning engine that thinks before it writes.</em>
</p>
