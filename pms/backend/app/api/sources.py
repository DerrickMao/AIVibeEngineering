import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import HealthResult, MarketDataAdapter
from app.adapters.forms import form_fields
from app.adapters.registry import all_adapter_classes, get_adapter_class
from app.core.config import get_settings
from app.core.crypto import SecretKeyError
from app.core.db import get_session
from app.models import DataSource
from app.schemas.data_source import SourceCreate, SourceOut, SourceType, SourceUpdate, TestRequest
from app.services import source_config
from app.services.source_config import ConfigError

router = APIRouter(prefix="/api/sources", tags=["sources"])


def _adapter_or_400(type_: str) -> type[MarketDataAdapter]:
    cls = get_adapter_class(type_)
    if cls is None:
        raise HTTPException(400, f"不支持的数据源类型：{type_}")
    return cls


async def _source_or_404(session: AsyncSession, source_id: int) -> DataSource:
    src = await session.get(DataSource, source_id)
    if src is None:
        raise HTTPException(404, "数据源不存在")
    return src


def _out(src: DataSource) -> SourceOut:
    cls = get_adapter_class(src.type)
    public, filled = source_config.mask(cls, src.config or {})
    return SourceOut(
        id=src.id,
        name=src.name,
        type=src.type,
        type_name=cls.display_name if cls else src.type,
        asset_classes=sorted(cls.asset_classes) if cls else [],
        config=public,
        secrets_set=filled,
        enabled=src.enabled,
        poll_interval_sec=src.poll_interval_sec,
        market_hours_only=src.market_hours_only,
        proxy=src.proxy,
        status=src.status,
        last_error=src.last_error,
        latency_ms=src.latency_ms,
        last_checked_at=src.last_checked_at,
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


async def _commit(session: AsyncSession, name: str) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, f"已经有一个叫「{name}」的数据源了，换个名称。") from exc


async def _run_test(cls: type[MarketDataAdapter], config, proxy: str | None) -> HealthResult:
    timeout = get_settings().test_timeout_sec
    try:
        async with cls(config, proxy) as adapter:
            return await asyncio.wait_for(adapter.test_connection(), timeout)
    except asyncio.TimeoutError:
        return HealthResult(ok=False, message=f"{timeout:.0f} 秒内没有响应。检查网络，或给这个数据源配置代理。")
    except Exception as exc:  # 适配器的任何异常都转成一条可读的失败结果，而不是 500
        return HealthResult(ok=False, message=f"{exc.__class__.__name__}: {str(exc)[:300]}")


@router.get("/types", response_model=list[SourceType])
async def list_types() -> list[SourceType]:
    return [
        SourceType(
            type=cls.type,
            name=cls.display_name,
            description=cls.description,
            group=cls.group,
            key_hint=cls.key_hint,
            asset_classes=sorted(cls.asset_classes),
            capabilities=sorted(cls.capabilities),
            fields=form_fields(cls.Config),
        )
        for cls in all_adapter_classes()
    ]


@router.get("", response_model=list[SourceOut])
async def list_sources(session: AsyncSession = Depends(get_session)) -> list[SourceOut]:
    rows = (await session.scalars(select(DataSource).order_by(DataSource.id))).all()
    return [_out(r) for r in rows]


@router.post("", response_model=SourceOut, status_code=201)
async def create_source(body: SourceCreate, session: AsyncSession = Depends(get_session)) -> SourceOut:
    cls = _adapter_or_400(body.type)
    try:
        config = source_config.validate_config(cls, body.config)
        stored = source_config.to_storage(cls, config)
    except (ConfigError, SecretKeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    src = DataSource(
        name=body.name,
        type=body.type,
        config=stored,
        enabled=body.enabled,
        poll_interval_sec=body.poll_interval_sec,
        market_hours_only=body.market_hours_only,
        proxy=body.proxy,
    )
    session.add(src)
    await _commit(session, body.name)
    await session.refresh(src)
    return _out(src)


@router.post("/test", response_model=HealthResult)
async def test_unsaved(body: TestRequest, session: AsyncSession = Depends(get_session)) -> HealthResult:
    cls = _adapter_or_400(body.type)
    stored = None
    if body.source_id is not None:
        src = await _source_or_404(session, body.source_id)
        if src.type != body.type:
            raise HTTPException(400, "数据源类型与已保存的不一致")
        stored = src.config
    try:
        config = source_config.validate_config(cls, body.config, stored=stored)
    except (ConfigError, SecretKeyError) as exc:
        return HealthResult(ok=False, message=str(exc))
    return await _run_test(cls, config, body.proxy)


@router.get("/{source_id}", response_model=SourceOut)
async def get_source(source_id: int, session: AsyncSession = Depends(get_session)) -> SourceOut:
    return _out(await _source_or_404(session, source_id))


@router.put("/{source_id}", response_model=SourceOut)
async def update_source(
    source_id: int, body: SourceUpdate, session: AsyncSession = Depends(get_session)
) -> SourceOut:
    src = await _source_or_404(session, source_id)
    cls = _adapter_or_400(src.type)
    try:
        config = source_config.validate_config(
            cls, body.config, stored=src.config, clear_secrets=body.clear_secrets
        )
        new_stored = source_config.to_storage(cls, config)
    except (ConfigError, SecretKeyError) as exc:
        raise HTTPException(422, str(exc)) from exc

    connection_changed = (
        source_config.from_storage(cls, src.config).model_dump() != config.model_dump()
        or src.proxy != body.proxy
    )
    src.name = body.name
    src.config = new_stored
    src.enabled = body.enabled
    src.poll_interval_sec = body.poll_interval_sec
    src.market_hours_only = body.market_hours_only
    src.proxy = body.proxy
    if connection_changed:
        # 连接参数变了，旧的检测结果不再可信
        src.status, src.last_error, src.latency_ms, src.last_checked_at = "unknown", None, None, None
    await _commit(session, body.name)
    await session.refresh(src)
    return _out(src)


@router.delete("/{source_id}", status_code=204)
async def delete_source(source_id: int, session: AsyncSession = Depends(get_session)) -> None:
    src = await _source_or_404(session, source_id)
    await session.delete(src)
    await session.commit()


@router.post("/{source_id}/test", response_model=HealthResult)
async def test_saved(source_id: int, session: AsyncSession = Depends(get_session)) -> HealthResult:
    """测试已保存的数据源，并把结果记到它的状态上。"""
    src = await _source_or_404(session, source_id)
    cls = _adapter_or_400(src.type)
    try:
        config = source_config.from_storage(cls, src.config)
    except (ConfigError, SecretKeyError) as exc:
        result = HealthResult(ok=False, message=str(exc))
    else:
        result = await _run_test(cls, config, src.proxy)
    src.status = "ok" if result.ok else "failed"
    src.last_error = None if result.ok else result.message
    src.latency_ms = result.latency_ms
    src.last_checked_at = datetime.now(UTC)
    await session.commit()
    return result
