"""Tests for the OpenAPI schema validator."""

from __future__ import annotations

import pytest

from mimo_spec.validator.schema_validator import SchemaValidator


@pytest.fixture
def validator() -> SchemaValidator:
    return SchemaValidator()


def test_valid_minimal_spec(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test API", "version": "1.0.0"},
        "paths": {
            "/users": {
                "get": {
                    "operationId": "listUsers",
                    "responses": {"200": {"description": "Success"}},
                }
            }
        },
    }
    result = validator.validate(spec)
    assert result.is_valid is True


def test_missing_openapi_version(validator: SchemaValidator) -> None:
    spec = {
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {},
    }
    result = validator.validate(spec)
    assert result.is_valid is False
    assert any("openapi" in e.lower() for e in result.errors)


def test_missing_info(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "paths": {},
    }
    result = validator.validate(spec)
    assert result.is_valid is False


def test_missing_paths(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test", "version": "1.0.0"},
    }
    result = validator.validate(spec)
    assert result.is_valid is False


def test_empty_paths_warning(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {},
    }
    result = validator.validate(spec)
    # Empty paths is technically valid but should warn
    assert any("no paths" in w.lower() for w in result.warnings)


def test_missing_responses_error(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {
            "/test": {
                "get": {"operationId": "test"}
            }
        },
    }
    result = validator.validate(spec)
    assert any("responses" in e.lower() for e in result.errors)


def test_missing_operation_id_warning(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {
            "/test": {
                "get": {"responses": {"200": {"description": "OK"}}}
            }
        },
    }
    result = validator.validate(spec)
    assert any("operationId" in w for w in result.warnings)


def test_dangling_ref_warning(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {},
        "components": {
            "schemas": {
                "Foo": {"type": "object", "properties": {"bar": {"$ref": "#/components/schemas/Bar"}}}
            }
        },
    }
    result = validator.validate(spec)
    assert any("dangling" in w.lower() or "Bar" in w for w in result.warnings)


def test_full_valid_spec(validator: SchemaValidator) -> None:
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Full API", "version": "2.0.0", "description": "A complete API"},
        "servers": [{"url": "https://api.example.com"}],
        "tags": [{"name": "users"}],
        "paths": {
            "/users/{id}": {
                "get": {
                    "operationId": "getUser",
                    "tags": ["users"],
                    "parameters": [
                        {"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}
                    ],
                    "responses": {
                        "200": {"description": "User found", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/User"}}}},
                        "404": {"description": "Not found"},
                    },
                }
            }
        },
        "components": {
            "schemas": {
                "User": {
                    "type": "object",
                    "required": ["id", "name"],
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                    },
                }
            }
        },
    }
    result = validator.validate(spec)
    assert result.is_valid is True
