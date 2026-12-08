"""数据源适配器的统一接口。

接入一个新的行情源 = 写一个 MarketDataAdapter 子类并用 @register 注册。
Config 是 Pydantic 模型，前端的配置表单由它自动生成，所以不需要改前端。
"""

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel


class AssetClass(StrEnum):
    STOCK_CN = "stock_cn"
    STOCK_HK = "stock_hk"
    STOCK_US = "stock_us"
    CRYPTO = "crypto"
    PREDICTION = "prediction"
    CUSTOM = "custom"


class Capability(StrEnum):
    QUOTE = "quote"
    BARS = "bars"
    SEARCH = "search"
    FX = "fx"


class HealthResult(BaseModel):
    ok: bool
    latency_ms: int | None = None
    message: str = ""
    # 测试时取到的一条样例行情，给用户确认用
    sample: dict[str, Any] | None = None


class InstrumentInfo(BaseModel):
    symbol: str  # 该数据源里的代码
    name: str
    asset_class: AssetClass
    currency: str | None = None
    meta: dict[str, Any] = {}


class Quote(BaseModel):
    symbol: str
    price: Decimal
    ts: datetime
    prev_close: Decimal | None = None
    change_pct: Decimal | None = None
    volume: Decimal | None = None


class Bar(BaseModel):
    symbol: str
    interval: str
    ts: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None


class AdapterError(Exception):
    """适配器抛给上层的、可以直接展示给用户的错误。"""


class MarketDataAdapter(ABC):
    type: ClassVar[str]
    display_name: ClassVar[str]
    description: ClassVar[str] = ""
    group: ClassVar[str] = "其他"
    key_hint: ClassVar[str] = "无需 Key"
    asset_classes: ClassVar[frozenset[AssetClass]]
    capabilities: ClassVar[frozenset[Capability]]
    Config: ClassVar[type[BaseModel]]

    def __init__(self, config: BaseModel, proxy: str | None = None) -> None:
        self.config = config
        self.proxy = proxy or None

    @abstractmethod
    async def test_connection(self) -> HealthResult: ...

    async def search_instruments(self, keyword: str, limit: int = 20) -> list[InstrumentInfo]:
        raise NotImplementedError

    async def fetch_quotes(self, symbols: list[str]) -> list[Quote]:
        raise NotImplementedError

    async def fetch_bars(
        self, symbol: str, interval: str, start: datetime | None = None, limit: int = 500
    ) -> list[Bar]:
        raise NotImplementedError

    async def close(self) -> None:
        """释放连接等资源。"""

    async def __aenter__(self) -> "MarketDataAdapter":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()
