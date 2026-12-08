"""加密货币交易所行情，基于 ccxt。公共行情不需要 API Key。"""

import asyncio
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

import ccxt.async_support as ccxt_async
from ccxt.base.errors import (
    AuthenticationError,
    BadSymbol,
    BaseError,
    ExchangeNotAvailable,
    NetworkError,
    RateLimitExceeded,
)
from pydantic import BaseModel, Field

from app.adapters.base import (
    AdapterError,
    AssetClass,
    Bar,
    Capability,
    HealthResult,
    InstrumentInfo,
    MarketDataAdapter,
    Quote,
)
from app.adapters.registry import register


class CcxtConfig(BaseModel):
    exchange: Literal["binance", "okx", "bybit", "gate", "coinbase", "kraken"] = Field(
        "binance",
        title="交易所",
        json_schema_extra={
            "option_labels": {
                "binance": "Binance",
                "okx": "OKX",
                "bybit": "Bybit",
                "gate": "Gate",
                "coinbase": "Coinbase",
                "kraken": "Kraken",
            }
        },
    )
    market_type: Literal["spot", "swap"] = Field(
        "spot",
        title="行情类型",
        json_schema_extra={"option_labels": {"spot": "现货", "swap": "永续合约"}},
    )
    api_key: str | None = Field(
        None,
        title="API Key",
        description="只看行情可以留空。",
        json_schema_extra={"secret": True},
    )
    secret: str | None = Field(None, title="Secret", json_schema_extra={"secret": True})


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _ts(ms: int | None) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC) if ms else datetime.now(UTC)


def _friendly(exc: Exception) -> str:
    if isinstance(exc, AuthenticationError):
        return "API Key 或 Secret 不正确，或没有读取权限。"
    if isinstance(exc, RateLimitExceeded):
        return "请求过于频繁，被交易所限流了。稍后再试，或调大刷新间隔。"
    if isinstance(exc, ExchangeNotAvailable):
        return f"交易所拒绝了请求，可能是所在地区被限制，需要配置代理。（{str(exc)[:200]}）"
    if isinstance(exc, (NetworkError, asyncio.TimeoutError, OSError)):
        return f"连不上交易所。检查网络，或给这个数据源配置代理。（{str(exc)[:200]}）"
    return str(exc)[:300] or exc.__class__.__name__


@register
class CcxtAdapter(MarketDataAdapter):
    type = "ccxt"
    display_name = "加密货币交易所"
    description = "Binance、OKX、Bybit 等交易所的现货与合约行情"
    group = "加密货币"
    key_hint = "无需 Key"
    asset_classes = frozenset({AssetClass.CRYPTO})
    capabilities = frozenset({Capability.QUOTE, Capability.BARS, Capability.SEARCH})
    Config = CcxtConfig

    config: CcxtConfig

    def __init__(self, config: CcxtConfig, proxy: str | None = None) -> None:
        super().__init__(config, proxy)
        params: dict[str, Any] = {
            "enableRateLimit": True,
            "timeout": 15_000,
            "options": {"defaultType": config.market_type},
        }
        if config.api_key:
            params["apiKey"] = config.api_key
        if config.secret:
            params["secret"] = config.secret
        if self.proxy:
            key = "socks_proxy" if self.proxy.startswith("socks") else "https_proxy"
            params[key] = self.proxy
        self._ex = getattr(ccxt_async, config.exchange)(params)

    async def close(self) -> None:
        await self._ex.close()

    async def _markets(self) -> dict[str, Any]:
        try:
            return await self._ex.load_markets()
        except BaseError as exc:
            raise AdapterError(_friendly(exc)) from exc

    def _wanted(self, market: dict[str, Any]) -> bool:
        return market.get("active") is not False and market.get("type") == self.config.market_type

    async def test_connection(self) -> HealthResult:
        started = time.perf_counter()
        try:
            markets = await self._ex.load_markets()
            preferred = ["BTC/USDT", "BTC/USDT:USDT", "BTC/USD", "BTC/USD:USD"]
            symbol = next((s for s in preferred if s in markets and self._wanted(markets[s])), None)
            symbol = symbol or next((s for s, m in markets.items() if self._wanted(m)), None)
            if symbol is None:
                return HealthResult(ok=False, message="连接成功，但这个交易所没有该类型的交易对。")
            ticker = await self._ex.fetch_ticker(symbol)
        except (BaseError, OSError, asyncio.TimeoutError) as exc:
            return HealthResult(ok=False, message=_friendly(exc))
        latency = int((time.perf_counter() - started) * 1000)
        return HealthResult(
            ok=True,
            latency_ms=latency,
            message=f"连接成功，取到 {symbol} 的行情。",
            sample={
                "symbol": symbol,
                "last": ticker.get("last"),
                "ts": _ts(ticker.get("timestamp")).isoformat(),
            },
        )

    async def search_instruments(self, keyword: str, limit: int = 20) -> list[InstrumentInfo]:
        kw = keyword.strip().upper()
        out = []
        for symbol, m in (await self._markets()).items():
            if not self._wanted(m) or kw not in symbol.upper():
                continue
            out.append(
                InstrumentInfo(
                    symbol=symbol,
                    name=symbol,
                    asset_class=AssetClass.CRYPTO,
                    currency=m.get("quote"),
                    meta={"base": m.get("base"), "exchange": self.config.exchange},
                )
            )
        # 以关键词开头的排前面（搜 BTC 时 BTC/USDT 应在 WBTC/USDT 前）
        out.sort(key=lambda i: (not i.symbol.upper().startswith(kw), len(i.symbol)))
        return out[:limit]

    def _to_quote(self, t: dict[str, Any]) -> Quote | None:
        if t.get("last") is None:
            return None
        return Quote(
            symbol=t["symbol"],
            price=_dec(t["last"]),
            ts=_ts(t.get("timestamp")),
            prev_close=_dec(t.get("previousClose") or t.get("open")),
            change_pct=_dec(t.get("percentage")),
            volume=_dec(t.get("baseVolume")),
        )

    async def fetch_quotes(self, symbols: list[str]) -> list[Quote]:
        if not symbols:
            return []
        try:
            if self._ex.has.get("fetchTickers"):
                tickers = list((await self._ex.fetch_tickers(symbols)).values())
            else:
                tickers = await asyncio.gather(*(self._ex.fetch_ticker(s) for s in symbols))
        except BadSymbol as exc:
            raise AdapterError(f"交易所不认识这个代码：{exc}") from exc
        except BaseError as exc:
            raise AdapterError(_friendly(exc)) from exc
        return [q for q in map(self._to_quote, tickers) if q is not None]

    async def fetch_bars(
        self, symbol: str, interval: str, start: datetime | None = None, limit: int = 500
    ) -> list[Bar]:
        since = int(start.timestamp() * 1000) if start else None
        try:
            rows = await self._ex.fetch_ohlcv(symbol, timeframe=interval, since=since, limit=limit)
        except BaseError as exc:
            raise AdapterError(_friendly(exc)) from exc
        return [
            Bar(
                symbol=symbol, interval=interval, ts=_ts(r[0]),
                open=_dec(r[1]), high=_dec(r[2]), low=_dec(r[3]), close=_dec(r[4]), volume=_dec(r[5]),
            )
            for r in rows
        ]
