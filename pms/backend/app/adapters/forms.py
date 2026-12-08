"""把适配器的 Pydantic Config 转成前端能直接渲染的表单字段列表。"""

from typing import Any

from pydantic import BaseModel
from pydantic_core import PydanticUndefined


def secret_fields(config_cls: type[BaseModel]) -> set[str]:
    out = set()
    for name, field in config_cls.model_fields.items():
        extra = field.json_schema_extra
        if isinstance(extra, dict) and extra.get("secret"):
            out.add(name)
    return out


def _unwrap_nullable(prop: dict[str, Any]) -> dict[str, Any]:
    """Optional[X] 在 JSON Schema 里是 anyOf[X, null]，取出 X。"""
    variants = [v for v in prop.get("anyOf", []) if v.get("type") != "null"]
    if len(variants) == 1:
        return {**prop, **variants[0]}
    return prop


def form_fields(config_cls: type[BaseModel]) -> list[dict[str, Any]]:
    schema = config_cls.model_json_schema()
    defs = schema.get("$defs", {})
    required = set(schema.get("required", []))
    fields = []
    for name, raw in schema.get("properties", {}).items():
        prop = _unwrap_nullable(raw)
        if "$ref" in prop:
            prop = {**prop, **defs[prop["$ref"].split("/")[-1]]}
        model_field = config_cls.model_fields[name]

        if prop.get("secret"):
            kind = "password"
        elif "enum" in prop:
            kind = "select"
        elif prop.get("type") == "boolean":
            kind = "switch"
        elif prop.get("type") in ("integer", "number"):
            kind = "number"
        elif prop.get("multiline"):
            kind = "textarea"
        else:
            kind = "text"

        field: dict[str, Any] = {
            "name": name,
            "label": prop.get("title", name),
            "kind": kind,
            "required": name in required,
            "help": prop.get("description"),
            "default": None if model_field.default is PydanticUndefined else model_field.default,
        }
        if kind == "select":
            labels = prop.get("option_labels", {})
            field["options"] = [{"value": v, "label": labels.get(v, str(v))} for v in prop["enum"]]
        fields.append(field)
    return fields
