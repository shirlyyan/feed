# 项目研发规范与 AI 协作红线

#### 一、目录与多端边界
- 业务源码统一放入 `src/`（多端项目按 `src/backend/`、`src/frontend/`、`src/mobile/` 拆分）。
- 测试代码统一放入 `test/`；每次测试或压测日志与证据存入 `test-results/[YYYY-MM-DD]-[brief-description]/`。
- 禁止在未经确认的情况下随意新建未约定的顶层目录。

#### 二、文档分工与架构同步纪律
- `docs/spec.md`：需求规格说明书（唯一需求准绳，SSOT）。
- `docs/architecture.md`：系统架构、目录职责、各端边界与存储/接口契约。
- 若改动新增了目录、核心模块或调整了技术栈/存储/接口契约，提交前必须同步更新 `docs/architecture.md` 与本文件。

#### 三、技术栈与确定性验证门禁
- **项目形态与技术栈**：单仓前后端分离。前端 React 19 + Vite；后端 Python 3.12 + FastAPI + SQLAlchemy 2.x + PostgreSQL 18；异步转码使用 Redis + Celery + FFmpeg；本地 `data/` 目录模拟对象存储。
- **数据库**：复用本机已有 Docker 容器 `pgsql`（PostgreSQL 18，端口 5432），业务库 `feed`、测试库 `feed_test`，账号 `feed/feed`；不要改动同容器内其他库。
- **Redis**：复用本机已有 Docker 容器 `redis`（redis:7-alpine，端口 6379，密码 `changethis`，AOF 开启）；Celery broker 用 0 号库，结果后端用 1 号库。
- **FFmpeg**：本机 Homebrew 安装，Celery worker 直接调用 `ffmpeg` / `ffprobe`。
- **存储**：`FEED_FILE_STORAGE=local|r2`，代码默认 local；当前 `.env` 已切 `r2`。R2 配置在 `src/backend/.env`（已被 git 忽略，禁止提交密钥）。R2 桶 `feed-demo`，上传走 Multipart 预签名，转码从 R2 下载/上传，播放使用 `https://feed-cdn.astromew.com` 的 CDN 公共 URL（`FEED_R2_PUBLIC_DEV_DOMAIN`）。Cloudflare API token 存于 `.env` 与 `~/.config/cloudflare/feed-r2-cdn.token`。
- **检查与测试命令**（在仓库根目录执行）：
  - 安装依赖：`uv sync --project src/backend`
  - 运行测试：`uv run --project src/backend pytest test/backend -v`
  - 启动 API：`uv run --project src/backend uvicorn app.main:app --app-dir src/backend --reload --port 8000`
  - 启动 worker：`PYTHONPATH=src/backend uv run --project src/backend celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo`
  - 前端依赖：`cd src/frontend && npm install`
  - 启动前端：`cd src/frontend && npm run dev`（5173 端口，`/api`、`/media` 代理到 8000）
  - 构建前端：`cd src/frontend && npm run build`
- 每次修改代码后必须执行检查与测试，并将完整运行日志存入 `test-results/[YYYY-MM-DD]-[brief-description]/`（退出码非 0 禁止提交）。

#### 四、会话与状态交接纪律
- 新需求先写入 `docs/spec.md` 草案并用 `/grill-me` 对齐边界，确认后用 `/to-spec` 冻结，禁止未对齐直接写业务代码。
- 单次窗口只推进 1 个垂直切片 Ticket（`docs/tickets/`）。
- 每次阶段切换、Ticket 完成或执行 `/clear` 前，必须运行 `/handoff` 在 `docs/handoffs/` 生成 `[YYYY-MM-DD]-[brief-description].md`；新窗口启动时优先读取 `CLAUDE.md`、`docs/architecture.md` 和 `docs/handoffs/` 下最新交接单。
