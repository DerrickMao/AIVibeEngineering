from decimal import Decimal

from app.adapters.ccxt_adapter import CcxtAdapter, CcxtConfig


async def test_search_quotes_bars():
    async with CcxtAdapter(CcxtConfig()) as a:
        found = await a.search_instruments("btc")
        assert [i.symbol for i in found] == ["BTC/USDT", "WBTC/USDT"]  # 只有现货，前缀匹配在前
        assert found[0].currency == "USDT"

        quotes = await a.fetch_quotes(["BTC/USDT", "ETH/USDT"])
        assert len(quotes) == 2
        assert quotes[0].price == Decimal("96412.5") and quotes[0].change_pct == Decimal("1.25")
        assert quotes[0].ts.tzinfo is not None

        bars = await a.fetch_bars("BTC/USDT", "1m")
        assert bars[0].close == Decimal("1.5") and bars[0].ts.year == 2026
