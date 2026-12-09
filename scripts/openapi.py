"""The HTTP API's OpenAPI schema, and the shapes of its models the TypeScript contract is held to.

`just contract-shapes` writes `packages/api/python-shapes.json`: every model the
API sends or takes, each field by name, with the literals it allows. `@fo/api`'s
`Shapes.test.ts` holds its schemas to it, and `tests/scripts/test_openapi.py`
holds it to the models, so a field added in Python fails one until both say it.

Read from the app's routes rather than fetched from a running server, so it
needs no port, no credentials and nothing listening. The routes close over the
wiring without calling it, so the real one is safe to hand over.

    uv run python scripts/openapi.py           # the OpenAPI document, to stdout
    uv run python scripts/openapi.py --shapes  # the shapes, to packages/api/python-shapes.json
"""

import json
import sys
from pathlib import Path

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web.api import create_app
from thefrontoffice.wiring import Wiring

SHAPES = Path(__file__).resolve().parent.parent / "packages" / "api" / "python-shapes.json"

type Node = dict[str, object]


def schema(wiring: Wiring) -> dict[str, object]:
    """The schema the API serves at `/api/openapi.json`."""
    return create_app(wiring).openapi()


def _literals(node: object, models: dict[str, object]) -> list[object]:
    """The literals a field allows, through a nullable union or a named one; none where it takes any value of its type."""
    if not isinstance(node, dict):
        return []
    ref = node.get("$ref")
    if isinstance(ref, str):
        named = models.get(ref.rsplit("/", 1)[1])
        return _literals(named, models) if isinstance(named, dict) and "properties" not in named else []
    if isinstance(node.get("enum"), list):
        return sorted(node["enum"], key=str)
    branches = node.get("anyOf")
    if isinstance(branches, list):
        return [value for branch in branches for value in _literals(branch, models)]
    return []


def shapes(spec: dict[str, object]) -> dict[str, dict[str, list[object]]]:
    """Every model with fields, each field by name with the literals it allows (empty where any)."""
    components = spec.get("components")
    models = components.get("schemas", {}) if isinstance(components, dict) else {}
    assert isinstance(models, dict)
    found: dict[str, dict[str, list[object]]] = {}
    for name, model in sorted(models.items()):
        properties = model.get("properties") if isinstance(model, dict) else None
        if isinstance(properties, dict):
            found[name] = {field: _literals(node, models) for field, node in sorted(properties.items())}
    return found


def rendered(spec: dict[str, object]) -> str:
    """The shapes as the committed file holds them."""
    return json.dumps(shapes(spec), indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    spec = schema(bootstrap.wiring())
    if "--shapes" in args:
        SHAPES.write_text(rendered(spec), encoding="utf-8")
        return 0
    json.dump(spec, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
