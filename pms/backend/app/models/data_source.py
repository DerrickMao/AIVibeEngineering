from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

JsonType = JSON().with_variant(JSONB(), "postgresql")


class DataSource(Base):
    """一个已配置的行情数据源实例。"""

    __tablename__ = "data_source"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    type: Mapped[str] = mapped_column(String(50), index=True)
    # 适配器自己的配置；其中的密钥字段以密文保存
    config: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    poll_interval_sec: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    market_hours_only: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    proxy: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # unknown / ok / failed
    status: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
