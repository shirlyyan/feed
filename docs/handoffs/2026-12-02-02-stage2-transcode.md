# 交接档案：阶段 2 代码完成，待 FFmpeg 验证

- **日期**：2026-12-02
- **阶段**：Stage 2 — Celery + Redis 异步 FFmpeg 转码
- **状态**：代码完成；3 个依赖 FFmpeg 的测试待本机安装完成后运行

## 已完成

- `video_renditions` 表（档位、进度、错误、文件信息）
- `app/celery_app.py`、`app/tasks/transcode.py`
- `app/services/transcode_service.py`：
  - ffprobe 读取时长/宽高
  - 档位 1080p/720p/360p，按短边缩放且不上采样
  - `libx264` + AAC，`-movflags +faststart`
  - 解析 `-progress` 回写进度（每 5% 落库）
  - 最高档抽封面
- 上传 `complete` 后投递任务；投递失败只记日志，不影响上传
- `GET /api/videos/{video_id}` 返回视频与转码进度

## 环境状态

- PostgreSQL：复用 Docker 容器 `pgsql`（18.7，5432）
- Redis：复用 Docker 容器 `redis`（7-alpine，6379，密码 `changethis`，AOF）
- FFmpeg：**用户正在另一个窗口通过 Homebrew 安装**，尚未进入 PATH

## 验证证据

- `test-results/2026-12-02-stage2-transcode/pytest.log`：9 passed / 3 skipped，退出码 0
- `test-results/2026-12-02-stage2-transcode/celery-smoke.log`：Redis PING True，`transcode_video` 已注册

## 下一步

1. 用户安装完成后执行 `ffmpeg -version && ffprobe -version` 确认。
2. 重跑全量测试，确认 3 个转码用例由 skipped 变为 passed。
3. 真实跑一次上传 → worker 转码 → `GET /api/videos/{id}` 查看 `ready`。
4. 通过后进入阶段 3：Feed 游标分页 + HTTP Range。

## 常用命令（仓库根目录）

```bash
uv sync --project src/backend
uv run --project src/backend pytest test/backend -v
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --reload --port 8000
PYTHONPATH=src/backend uv run --project src/backend celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo
```
