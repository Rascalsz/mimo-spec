"""Prompt templates for MiMo reasoning engine."""

from __future__ import annotations

SYSTEM_PROMPT = """\
You are an expert API documentation engineer. Your task is to analyze source code \
of HTTP route handlers and produce precise OpenAPI 3.1 operation objects.

You MUST reason deeply about:
1. All possible request parameters (path, query, header, cookie) with correct types
2. Request body schema — infer field types, constraints, and required fields
3. All response status codes (success AND error paths) with schemas
4. Realistic request/response examples
5. Edge cases: validation errors, auth failures, rate limits, not-found, conflicts
6. Security requirements (auth schemes)

Output ONLY valid JSON matching the schema below. No markdown, no explanation.
"""

HANDLER_ANALYSIS_PROMPT = """\
Analyze this {framework} route handler and produce a complete OpenAPI 3.1 operation object.

## Route Metadata
- **Path**: `{path}`
- **Method**: `{method}`
- **Function**: `{function_name}`
- **File**: `{file_path}:{line_number}`
- **Auth Required**: {auth_required}

## Source Code
```
{source_code}
```

## Additional Context
- Parameters detected statically: {params_json}
- Request body hint: {body_hint}
- Response hints: {response_hints}

## Required Output (JSON)
Produce a JSON object with these top-level keys:
{{
  "operation": {{ ... }},        // OpenAPI 3.1 Operation Object
  "schemas": {{ ... }},          // Component schemas referenced by $ref
  "examples": {{ ... }},         // Named examples for request/response
  "edge_cases": [ ... ]          // List of edge-case descriptions you identified
}}

Think step by step. Consider every code path. Be exhaustive with error responses.
"""

BATCH_SUMMARY_PROMPT = """\
You have analyzed {route_count} route handlers from a {framework} codebase.

Here is the list of all operations:
{operations_summary}

Now produce the final OpenAPI 3.1 document structure:
1. Merge all operations into a unified `paths` object
2. Deduplicate and merge all component schemas
3. Add appropriate `info`, `servers`, `tags`, and `security` sections
4. Ensure all $ref pointers are valid

Output the complete OpenAPI 3.1 JSON document.
"""
