# 交接档案：阶段 4 前端代码完成

- **日期**：2026-12-02
- **阶段**：Stage 4 — React 上传台与滑动 Feed
- **状态**：代码完成；前端构建通过，真实视频端到端联调待 FFmpeg

## 已完成

- `src/frontend/`：Vite + React 19 单页应用
- 上传台：
  - Web Crypto 整文件 SHA-256
  - `check` 的 instant / resume / new 三分支
  - XHR 分片上传与精确进度
  - 合并、转码状态轮询、档位进度展示
- Feed：
  - 全屏 scroll-snap 上下滑动
  - IntersectionObserver 只播放当前项
  - 静音自动播放，点击切换声音
  - 进入可见区调用播放计数
- 预加载：
  - 后 2 条视频各取前 256 KB Range
  - LRU 最多 3 段
  - 滑动时 AbortController 取消旧请求
  - 左下角展示缓存段数 / 取消次数 / 字节数
- 后端新增 CORS（5173），Vite 开发代理 `/api`、`/media`

## 验证证据

- `test-results/2026-12-02-stage4-frontend/build.log`：构建成功，41 modules
- `test-results/2026-12-02-stage4-frontend/npm-install.log`
- `test-results/2026-12-02-stage4-frontend/pytest.log`：15 passed，3 skipped

## 待完成

- 本机 FFmpeg 仍未进入 PATH，阶段 2 的 3 个转码用例尚未真实运行
- 待 FFmpeg 就绪后：上传真实视频 → worker 转码 → Feed 播放 → 观察预加载/取消
- 5 项作业文档尚未整理

## 端到端启动顺序

```bash
# 1. API
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --reload --port 8000

# 2. Celery worker（另开终端）
PYTHONPATH=src/backend uv run --project src/backend celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo

# 3. 前端（另开终端）
cd src/frontend && npm run dev
```
