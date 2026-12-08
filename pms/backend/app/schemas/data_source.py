from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FormField(BaseModel):
    name: str
    label: str
    kind: str  # text / password / number / select / switch / textarea
    required: bool
    help: str | None = None
    default: Any = None
    options: list[dict[str, Any]] | None = None


class SourceType(BaseModel):
    type: str
    name: str
    description: str
    group: str
    key_hint: str
    asset_classes: list[str]
    capabilities: list[str]
    fields: list[FormField]


def _normalize_proxy(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not v.startswith(("http://", "https://", "socks5://", "socks5h://", "socks4://")):
        raise ValueError("代理地址要以 http://、https:// 或 socks5:// 开头")
    return v


class _Common(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    config: dict[str, Any] = {}
    enabled: bool = True
    poll_interval_sec: int = Field(10, ge=1, le=86_400)
    market_hours_only: bool = True
    proxy: str | None = Field(None, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("名称不能为空")
        return v

    @field_validator("proxy")
    @classmethod
    def _check_proxy(cls, v: str | None) -> str | None:
        return _normalize_proxy(v)


class SourceCreate(_Common):
    type: str


class SourceUpdate(_Common):
    """整体更新。密钥字段留空表示沿用已保存的值。"""

    clear_secrets: list[str] = []


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    type_name: str
    asset_classes: list[str]
    # 密钥字段不返回，只在 secrets_set 里说明哪些已经填过
    config: dict[str, Any]
    secrets_set: list[str]
    enabled: bool
    poll_interval_sec: int
    market_hours_only: bool
    proxy: str | None
    status: str
    last_error: str | None
    latency_ms: int | None
    last_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TestRequest(BaseModel):
    """测试尚未保存的表单内容。带 source_id 时，留空的密钥字段用已保存的值。"""

    type: str
    config: dict[str, Any] = {}
    proxy: str | None = None
    source_id: int | None = None

    @field_validator("proxy")
    @classmethod
    def _check_proxy(cls, v: str | None) -> str | None:
        return _normalize_proxy(v)
