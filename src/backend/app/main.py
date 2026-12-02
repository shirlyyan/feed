"""FastAPI 入口。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  确保所有 ORM 模型注册到 Base.metadata
from app.api.feed import router as feed_router
from app.api.media import router as media_router
from app.api.uploads import router as uploads_router
from app.api.videos import router as videos_router
from app.db import Base, engine, ensure_schema


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 轻量演示：启动时直接建表；生产环境应使用 Alembic 迁移
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    yield


app = FastAPI(title="Feed Demo API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(uploads_router)
app.include_router(videos_router)
app.include_router(feed_router)
app.include_router(media_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
