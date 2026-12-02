# 交接档案：阶段 1 完成

- **日期**：2026-12-02
- **阶段**：Stage 1 — 分片上传、秒传校验与落盘
- **状态**：已完成并验证

## 已完成

- 后端工程：`src/backend/app`（FastAPI + SQLAlchemy 2 + PostgreSQL 18）
- 三张表：`videos`、`upload_sessions`、`upload_parts`
- 接口：`check`（秒传/续传/新会话）、分片上传、合并、查询、放弃
- 本地存储抽象：`data/uploads/`、`data/originals/`
- 测试：`test/backend/test_stage1_upload.py`，8 个用例全部通过

## 环境约定

- 复用本机已有 Docker 容器 `pgsql`（PostgreSQL 18.7，端口 5432），未另起容器。
- 在该容器内新建独立账号 `feed` 与数据库 `feed`、`feed_test`；未改动 `astro`、`seen` 等其他库。
- Python 3.12（uv 管理），虚拟环境位于 `src/backend/.venv`。
- Redis 与 FFmpeg 尚未安装，阶段 2 开始前需确认安装方式。

## 验证证据

- `test-results/2026-12-02-stage1-upload/pytest.log`：8 passed，退出码 0
- `test-results/2026-12-02-stage1-upload/smoke.log`：`/health` 正常，开发库建表成功

## 下一步

1. 进入阶段 2：先讲解 Celery + Redis + FFmpeg 的转码流程、`video_renditions` 表与接口设计，等确认后再编码。
2. 需要先确认 Redis/FFmpeg 的安装方式（Homebrew 或 Docker）。
3. 阶段 2 完成后补架构文档中的转码数据流与关键取舍。

## 常用命令（仓库根目录）

```bash
uv sync --project src/backend
uv run --project src/backend pytest test/backend -v
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --reload --port 8000
```
