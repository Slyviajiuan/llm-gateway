"""DB session：预留 Postgres 异步连接，默认空实现。"""
from __future__ import annotations

from ..config import get_settings


def get_session_maker():
    settings = get_settings()
    if settings.db_backend == "postgres":
        # 生产环境：from sqlalchemy.ext.asyncio import create_async_engine, AsyncSessionMaker
        # engine = create_async_engine(settings.database_url, pool_size=20, max_overflow=10)
        # return async_sessionmaker(engine, expire_on_commit=False)
        raise NotImplementedError("Postgres 后端需安装 sqlalchemy[asyncio] 并实现")
    return None
