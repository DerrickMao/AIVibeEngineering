from sqlalchemy import select

from app.core import crypto
from app.core.db import SessionLocal
from app.models import DataSource

BODY = {"name": "Binance 现货", "type": "ccxt", "config": {"exchange": "binance"}}


async def _stored_config(source_id):
    async with SessionLocal() as s:
        return (await s.scalars(select(DataSource).where(DataSource.id == source_id))).one().config


async def test_types_describe_the_form(client):
    types = (await client.get("/api/sources/types")).json()
    ccxt = next(t for t in types if t["type"] == "ccxt")
    fields = {f["name"]: f for f in ccxt["fields"]}
    assert fields["exchange"]["kind"] == "select"
    assert {"value": "binance", "label": "Binance"} in fields["exchange"]["options"]
    assert fields["market_type"]["options"][0] == {"value": "spot", "label": "现货"}
    assert fields["api_key"]["kind"] == "password"
    assert fields["api_key"]["required"] is False


async def test_create_encrypts_and_hides_secrets(client):
    r = await client.post("/api/sources", json={**BODY, "config": {"exchange": "binance", "api_key": "KEY123", "secret": "SEC456"}})
    assert r.status_code == 201, r.text
    out = r.json()
    assert "api_key" not in out["config"] and "secret" not in out["config"]
    assert out["secrets_set"] == ["api_key", "secret"]
    assert "KEY123" not in r.text and "SEC456" not in r.text

    stored = await _stored_config(out["id"])
    assert stored["api_key"].startswith(crypto.PREFIX) and "KEY123" not in stored["api_key"]
    assert crypto.decrypt(stored["api_key"]) == "KEY123"

    listed = (await client.get("/api/sources")).text
    assert "KEY123" not in listed and crypto.PREFIX not in listed


async def test_update_keeps_blank_secrets_and_can_clear(client):
    sid = (await client.post("/api/sources", json={**BODY, "config": {"exchange": "binance", "api_key": "KEY123", "secret": "SEC456"}})).json()["id"]

    r = await client.put(f"/api/sources/{sid}", json={"name": "改名", "config": {"exchange": "binance", "api_key": "", "secret": "NEW"}})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "改名" and r.json()["secrets_set"] == ["api_key", "secret"]
    stored = await _stored_config(sid)
    assert crypto.decrypt(stored["api_key"]) == "KEY123"
    assert crypto.decrypt(stored["secret"]) == "NEW"

    r = await client.put(f"/api/sources/{sid}", json={"name": "改名", "config": {"exchange": "binance"}, "clear_secrets": ["api_key"]})
    assert r.json()["secrets_set"] == ["secret"]
    assert (await _stored_config(sid))["api_key"] is None


async def test_validation_errors(client):
    assert (await client.post("/api/sources", json={**BODY, "type": "nope"})).status_code == 400
    r = await client.post("/api/sources", json={**BODY, "config": {"exchange": "mtgox"}})
    assert r.status_code == 422 and "交易所" in r.json()["detail"]
    assert (await client.post("/api/sources", json={**BODY, "proxy": "127.0.0.1:7890"})).status_code == 422
    assert (await client.post("/api/sources", json={**BODY, "name": "   "})).status_code == 422

    assert (await client.post("/api/sources", json=BODY)).status_code == 201
    dup = await client.post("/api/sources", json=BODY)
    assert dup.status_code == 409 and "Binance 现货" in dup.json()["detail"]


async def test_saved_test_records_status(client, fake_exchange):
    sid = (await client.post("/api/sources", json={**BODY, "proxy": "http://127.0.0.1:7890"})).json()["id"]
    assert (await client.get(f"/api/sources/{sid}")).json()["status"] == "unknown"

    r = (await client.post(f"/api/sources/{sid}/test")).json()
    assert r["ok"] and r["sample"]["symbol"] == "BTC/USDT" and r["sample"]["last"] == 96412.5
    ex = fake_exchange.instances[-1]
    assert ex.params["https_proxy"] == "http://127.0.0.1:7890" and ex.closed
    src = (await client.get(f"/api/sources/{sid}")).json()
    assert src["status"] == "ok" and src["last_checked_at"] and src["last_error"] is None

    fake_exchange.fail = True
    r = (await client.post(f"/api/sources/{sid}/test")).json()
    assert not r["ok"] and "代理" in r["message"]
    src = (await client.get(f"/api/sources/{sid}")).json()
    assert src["status"] == "failed" and "连不上" in src["last_error"]

    # 改了连接参数后，旧的检测结果作废
    r = await client.put(f"/api/sources/{sid}", json={"name": BODY["name"], "config": {"exchange": "binance", "market_type": "swap"}})
    assert r.json()["status"] == "unknown" and r.json()["last_error"] is None


async def test_unsaved_test_uses_stored_secret_and_does_not_persist(client, fake_exchange):
    sid = (await client.post("/api/sources", json={**BODY, "config": {"exchange": "binance", "api_key": "KEY123"}})).json()["id"]
    r = (await client.post("/api/sources/test", json={"type": "ccxt", "config": {"exchange": "binance", "market_type": "swap"}, "source_id": sid, "proxy": "socks5://127.0.0.1:1080"})).json()
    assert r["ok"] and r["sample"]["symbol"] == "BTC/USDT:USDT"
    ex = fake_exchange.instances[-1]
    assert ex.params["apiKey"] == "KEY123" and ex.params["socks_proxy"] == "socks5://127.0.0.1:1080"
    assert (await client.get(f"/api/sources/{sid}")).json()["status"] == "unknown"

    r = (await client.post("/api/sources/test", json={"type": "ccxt", "config": {"exchange": "mtgox"}})).json()
    assert not r["ok"] and "交易所" in r["message"]


async def test_delete(client):
    sid = (await client.post("/api/sources", json=BODY)).json()["id"]
    assert (await client.delete(f"/api/sources/{sid}")).status_code == 204
    assert (await client.get(f"/api/sources/{sid}")).status_code == 404
    assert (await client.get("/api/sources")).json() == []
