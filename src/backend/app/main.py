"""FastAPI 入口。"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.feed import router as feed_router
from app.api.media import router as media_router
from app.api.uploads import router as uploads_router
from app.api.videos import router as videos_router

# 建表/改表统一由 Alembic 管理，启动时不再执行 create_all。
app = FastAPI(title="Feed Demo API", version="0.1.0")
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
