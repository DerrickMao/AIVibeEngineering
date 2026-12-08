"""数据源配置的校验、密钥加密与脱敏。"""

from typing import Any

from pydantic import BaseModel, ValidationError

from app.adapters.base import MarketDataAdapter
from app.adapters.forms import secret_fields
from app.core import crypto


class ConfigError(ValueError):
    """配置不合法，message 可以直接给用户看。"""


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def validate_config(
    adapter_cls: type[MarketDataAdapter],
    incoming: dict[str, Any],
    stored: dict[str, Any] | None = None,
    clear_secrets: list[str] | None = None,
) -> BaseModel:
    """校验表单提交的配置，返回明文的 Config 对象。

    stored 是库里已有的配置（密钥为密文）：提交时留空的密钥字段沿用旧值，
    除非出现在 clear_secrets 里。
    """
    secrets = secret_fields(adapter_cls.Config)
    clear = set(clear_secrets or [])
    data = {k: v for k, v in incoming.items() if not _blank(v)}
    for name in secrets:
        if name in data or name in clear:
            continue
        if stored and not _blank(stored.get(name)):
            data[name] = crypto.decrypt(stored[name])
    try:
        return adapter_cls.Config.model_validate(data)
    except ValidationError as exc:
        labels = {n: (f.title or n) for n, f in adapter_cls.Config.model_fields.items()}
        problems = []
        for err in exc.errors():
            field = str(err["loc"][0]) if err["loc"] else ""
            reason = "必填" if err["type"] == "missing" else err["msg"]
            problems.append(f"{labels.get(field, field)}：{reason}")
        raise ConfigError("；".join(problems)) from exc


def to_storage(adapter_cls: type[MarketDataAdapter], config: BaseModel) -> dict[str, Any]:
    secrets = secret_fields(adapter_cls.Config)
    out = config.model_dump(mode="json")
    for name in secrets:
        if _blank(out.get(name)):
            out[name] = None
        else:
            out[name] = crypto.encrypt(out[name])
    return out


def from_storage(adapter_cls: type[MarketDataAdapter], stored: dict[str, Any]) -> BaseModel:
    return validate_config(adapter_cls, {}, stored=stored)


def mask(adapter_cls: type[MarketDataAdapter] | None, stored: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """返回 (不含密钥的配置, 已填写的密钥字段名)。"""
    if adapter_cls is None:
        # 适配器已被移除：无法判断哪些是密钥，全部不返回
        return {}, []
    secrets = secret_fields(adapter_cls.Config)
    public = {k: v for k, v in stored.items() if k not in secrets}
    filled = sorted(k for k in secrets if not _blank(stored.get(k)))
    return public, filled
