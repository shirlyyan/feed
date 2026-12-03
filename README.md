# 短视频 Feed 流播放系统（面试作业 Demo）

可本地运行的短视频 Demo：分片上传与秒传、Celery + FFmpeg 异步转码、Feed 游标分页、HTTP Range 播放、端侧预加载与 LRU 缓存。

- **线上地址**：<https://feed.astromew.com>
- **生产部署**：见 `deploy/README.md`；服务器执行 `~/code/astro/astro_docker/deploy_feed.sh`

## 能力清单

- 分片上传：5 MB 分片、断点续传、单片幂等重传
- 秒传：文件级 SHA-256 去重，命中后一个字节都不用传
- 合并校验：服务端顺序合并并流式复算 SHA-256
- 异步转码：Celery + Redis 投递，FFmpeg 生成 1080p / 720p / 360p
- faststart：`-movflags +faststart`，moov 前置，支持边下边播
- Feed：只返回可播放视频，键集游标分页
- Range：单段 206、越界 416、64 KB 流式读文件
- 前端：单 React 应用，上传台 + 全屏滑动 Feed
- 预加载：后 2 条视频各取前 256 KB，LRU 缓存 3 段，滑动时取消旧请求

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 19 + Vite 6 |
| API | Python 3.12 + FastAPI + SQLAlchemy 2 |
| 数据库 | PostgreSQL 18 |
| 异步 | Redis 7 + Celery 5 |
| 转码 | FFmpeg / ffprobe |
| 存储 / CDN | 本地目录 / Cloudflare R2（S3 兼容，`FEED_FILE_STORAGE=local|r2`）+ `feed-cdn.astromew.com` CDN |

运行位置：API、Celery worker、前端、FFmpeg 都在本机；PostgreSQL 与 Redis 复用本机已有 Docker 容器。

## 本地运行

### 0. 前置依赖

- Python 3.12、[uv](https://docs.astral.sh/uv/)
- Node.js 22、npm
- FFmpeg：`brew install ffmpeg`
- Docker 容器：`pgsql`（PostgreSQL 18，5432）、`redis`（Redis 7，6379）

首次需要准备数据库与账号（本机已完成）：

```bash
docker exec pgsql psql -U postgres -d postgres -c "CREATE ROLE feed LOGIN PASSWORD 'feed' CREATEDB;"
docker exec pgsql psql -U postgres -d postgres -c "CREATE DATABASE feed OWNER feed;"
docker exec pgsql psql -U postgres -d postgres -c "CREATE DATABASE feed_test OWNER feed;"
```

Redis 连接信息见 `src/backend/.env.example`。

### 1. 启动 API

```bash
uv sync --project src/backend
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --reload --port 8000
```

### 2. 启动 Celery worker

```bash
PYTHONPATH=src/backend uv run --project src/backend celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo
```

### 3. 启动前端

```bash
cd src/frontend
npm install
npm run dev
```

打开 http://localhost:5173 ，Vite 会把 `/api`、`/media` 代理到 8000。

## 演示路径

1. 上传视频：观察 SHA-256 → 分片上传 → 合并 → 转码进度。
2. 再次上传同一文件：秒传，直接返回已有 `video_id`。
3. 切到 Feed：上下滑动，当前视频自动播放，后两条开始预加载。
4. 快速连续滑动：左下角“已取消”计数增加，旧预加载被中断。
5. 浏览器 Network 面板查看 `206 Partial Content` 与 `Content-Range`。

## 测试

```bash
uv run --project src/backend pytest test/backend -v
```

当前结果：18 passed（FFmpeg 安装后，转码用例已全部通过）。日志归档在 `test-results/`。

## 目录

```text
src/backend/    FastAPI、Celery、数据库与文件存储
src/frontend/   React 上传台与滑动 Feed
test/backend/   pytest 用例
docs/           规格、架构、Ticket、交接与作业文档
data/           运行时数据（git 忽略）
```

## 5 项作业文档

1. [完整系统架构图](docs/assignment/01-architecture.md)
2. [模块职责与技术选型](docs/assignment/02-modules.md)
3. [从上传到播放的数据流](docs/assignment/03-data-flow.md)
4. [核心模块设计与关键代码](docs/assignment/04-core-design.md)
5. [性能优化与技术取舍](docs/assignment/05-performance.md)
