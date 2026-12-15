"""Turn a Pydantic JSON Schema into the stricter subset vendors accept for constrained decoding.

Standard library only. Strict modes want every object closed (`additionalProperties: false`) with
every property required, and they reject many validation keywords. So the schema sent to the model
describes *shape* only. Value rules (ranges, lengths, quote checks) are enforced afterwards by Pydantic,
which stays the source of truth because vendor support differs by model.
"""

import copy
from typing import Any

# Validation keywords vendors may reject. Pydantic enforces these after the model replies.
_STRIPPED = frozenset(
    {
        "title",
        "default",
        "examples",
        "format",
        "pattern",
        "minLength",
        "maxLength",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minItems",
        "maxItems",
        "uniqueItems",
        "minProperties",
        "maxProperties",
        "readOnly",
        "writeOnly",
        "deprecated",
    }
)


def strictify_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a new schema. The input is never modified."""
    result: dict[str, Any] = _walk(copy.deepcopy(schema))
    return result


def _walk(node: Any) -> Any:
    if isinstance(node, list):
        return [_walk(item) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:  # siblings of $ref are not allowed in strict mode
        return {"$ref": node["$ref"]}

    if "allOf" in node and len(node["allOf"]) == 1 and isinstance(node["allOf"][0], dict):
        merged = {k: v for k, v in node.items() if k != "allOf"}
        merged.update(node["allOf"][0])
        return _walk(merged)

    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _STRIPPED:
            continue
        if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
            out[key] = {name: _walk(sub) for name, sub in value.items()}
        else:
            out[key] = _walk(value)

    properties = out.get("properties")
    if out.get("type") == "object" or isinstance(properties, dict):
        out["type"] = "object"
        names = list(properties) if isinstance(properties, dict) else []
        out["properties"] = properties if isinstance(properties, dict) else {}
        out["required"] = names
        out["additionalProperties"] = False
    return out
