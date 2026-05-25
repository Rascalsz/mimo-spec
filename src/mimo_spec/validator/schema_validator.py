"""Validate generated specs against the OpenAPI 3.1 meta-schema."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jsonschema
import yaml


# Minimal OpenAPI 3.1 required-fields schema (full meta-schema is ~400 KB)
_OPENAPI_31_SCHEMA = {
    "type": "object",
    "required": ["openapi", "info", "paths"],
    "properties": {
        "openapi": {
            "type": "string",
            "pattern": r"^3\.1\.\d+",
        },
        "info": {
            "type": "object",
            "required": ["title", "version"],
            "properties": {
                "title": {"type": "string"},
                "version": {"type": "string"},
                "description": {"type": "string"},
                "termsOfService": {"type": "string"},
                "contact": {"type": "object"},
                "license": {"type": "object"},
            },
        },
        "paths": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "patternProperties": {
                    r"^(get|post|put|patch|delete|head|options|trace)$": {
                        "type": "object",
                        "properties": {
                            "responses": {"type": "object"},
                        },
                    },
                },
            },
        },
        "components": {
            "type": "object",
            "properties": {
                "schemas": {"type": "object"},
                "securitySchemes": {"type": "object"},
            },
        },
        "servers": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["url"],
                "properties": {
                    "url": {"type": "string"},
                    "description": {"type": "string"},
                },
            },
        },
        "tags": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name"],
            },
        },
        "security": {"type": "array"},
    },
}


@dataclass
class ValidationResult:
    """Result of validating an OpenAPI spec."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        if self.is_valid:
            n_warn = len(self.warnings)
            return f"✅ Valid OpenAPI 3.1 spec" + (f" ({n_warn} warnings)" if n_warn else "")
        return f"❌ Invalid spec — {len(self.errors)} error(s): " + "; ".join(self.errors[:5])


class SchemaValidator:
    """Validates a generated spec against the OpenAPI 3.1 meta-schema + custom rules."""

    def validate(self, spec: dict[str, Any]) -> ValidationResult:
        """Run all validation checks on the spec."""
        errors: list[str] = []
        warnings: list[str] = []

        # 1. JSON Schema validation
        try:
            jsonschema.validate(instance=spec, schema=_OPENAPI_31_SCHEMA)
        except jsonschema.ValidationError as exc:
            errors.append(f"Schema validation: {exc.message}")
        except jsonschema.SchemaError as exc:
            errors.append(f"Meta-schema error: {exc.message}")

        # 2. Custom structural checks
        self._check_paths(spec, errors, warnings)
        self._check_schemas(spec, errors, warnings)
        self._check_refs(spec, errors, warnings)

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def validate_file(self, path: str | Path) -> ValidationResult:
        """Validate a spec from a file (YAML or JSON)."""
        path = Path(path)
        text = path.read_text(encoding="utf-8")

        if path.suffix in (".yaml", ".yml"):
            spec = yaml.safe_load(text)
        else:
            spec = json.loads(text)

        return self.validate(spec)

    def _check_paths(
        self, spec: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Validate path objects."""
        paths = spec.get("paths", {})

        if not paths:
            warnings.append("No paths defined in spec.")
            return

        for path, path_item in paths.items():
            if not isinstance(path_item, dict):
                errors.append(f"Path '{path}' is not a valid object.")
                continue

            operations = {
                k: v for k, v in path_item.items()
                if k in ("get", "post", "put", "patch", "delete", "head", "options", "trace")
            }

            if not operations:
                warnings.append(f"Path '{path}' has no operations.")

            for method, operation in operations.items():
                if not isinstance(operation, dict):
                    errors.append(f"Path '{path}' method '{method}' is not a valid object.")
                    continue

                # Check responses
                if "responses" not in operation:
                    errors.append(f"Path '{path}' method '{method}' missing 'responses'.")

                # Check operationId
                if "operationId" not in operation:
                    warnings.append(f"Path '{path}' method '{method}' missing 'operationId'.")

    def _check_schemas(
        self, spec: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Validate component schemas."""
        schemas = spec.get("components", {}).get("schemas", {})

        for name, schema in schemas.items():
            if not isinstance(schema, dict):
                errors.append(f"Schema '{name}' is not a valid object.")
                continue

            if "type" not in schema and "properties" not in schema and "$ref" not in schema:
                warnings.append(f"Schema '{name}' has no type, properties, or $ref.")

    def _check_refs(
        self, spec: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Check that all $ref pointers resolve within the spec."""
        schemas = spec.get("components", {}).get("schemas", {})
        spec_text = json.dumps(spec)
        import re

        ref_pattern = re.compile(r'"\$ref"\s*:\s*"#/components/schemas/(\w+)"')
        for match in ref_pattern.finditer(spec_text):
            ref_name = match.group(1)
            if ref_name not in schemas:
                warnings.append(f"Dangling $ref: '#/components/schemas/{ref_name}'")
