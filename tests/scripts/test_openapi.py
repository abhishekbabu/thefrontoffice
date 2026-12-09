"""Tests for the schema the UI's types are generated from: `scripts/openapi.py`."""

from typing import get_args

import openapi
from support.wiring import wiring as fake_wiring

from thefrontoffice.adapters.inbound.remedies import Remedy
from thefrontoffice.domain.errors import ErrorCode


def _enum(model: str, field: str) -> set[object]:
    """The values the schema allows `model.field`, read off the generated document."""
    node: object = openapi.schema(fake_wiring())
    for step in ("components", "schemas", model, "properties", field, "enum"):
        assert isinstance(node, dict), step
        node = node[step]
    assert isinstance(node, list)
    return set(node)


def test_the_schema_names_every_error_code_the_page_can_be_sent() -> None:
    """A code the server can send and the client's types do not know is a remedy nobody renders."""
    assert _enum("ErrorBody", "code") == set(get_args(ErrorCode))


def test_the_schema_carries_the_remedies_the_page_branches_on() -> None:
    assert _enum("Remedy", "action") == set(get_args(Remedy.model_fields["action"].annotation))


def test_the_committed_shapes_are_the_models_own() -> None:
    """`@fo/api` is held to this file: a model changed without `just contract-shapes` would hold it to the old one."""
    assert openapi.SHAPES.read_text(encoding="utf-8") == openapi.rendered(openapi.schema(fake_wiring()))


def test_shapes_name_each_field_with_the_literals_it_allows() -> None:
    spec: dict[str, object] = {
        "components": {
            "schemas": {
                "Mark": {
                    "properties": {
                        "tone": {"anyOf": [{"enum": ["good", "bad"]}, {"type": "null"}]},
                        "label": {"type": "string"},
                    }
                },
                "Access": {"enum": ["live"]},
            }
        }
    }

    assert openapi.shapes(spec) == {"Mark": {"label": [], "tone": ["bad", "good"]}}
