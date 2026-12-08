import os
import tempfile

from cryptography.fernet import Fernet

# 必须在导入 app 之前设置
_tmp = tempfile.mkdtemp()
os.environ["PMS_DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ["PMS_SECRET_KEY"] = Fernet.generate_key().decode()

import ccxt.async_support as ccxt_async  # noqa: E402
import pytest  # noqa: E402
from ccxt.base.errors import NetworkError  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


class FakeExchange:
    """代替真实交易所，记录收到的参数。"""

    instances: list["FakeExchange"] = []
    fail = False
    has = {"fetchTickers": True}

    def __init__(self, params):
        self.params = params
        self.closed = False
        FakeExchange.instances.append(self)

    async def load_markets(self):
        if FakeExchange.fail:
            raise NetworkError("connection refused")
        mk = lambda q, t="spot": {"active": True, "type": t, "quote": q, "base": "X"}  # noqa: E731
        return {
            "WBTC/USDT": mk("USDT"),
            "BTC/USDT": mk("USDT"),
            "ETH/USDT": mk("USDT"),
            "BTC/USDT:USDT": mk("USDT", "swap"),
        }

    async def fetch_ticker(self, symbol):
        return {"symbol": symbol, "last": 96412.5, "timestamp": 1796731200000,
                "percentage": 1.25, "baseVolume": 10.5, "open": 95000.0}

    async def fetch_tickers(self, symbols):
        return {s: await self.fetch_ticker(s) for s in symbols}

    async def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        return [[1796731200000, 1.0, 2.0, 0.5, 1.5, 100.0]]

    async def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
async def _db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(autouse=True)
def fake_exchange(monkeypatch):
    FakeExchange.instances = []
    FakeExchange.fail = False
    monkeypatch.setattr(ccxt_async, "binance", FakeExchange)
    return FakeExchange


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
