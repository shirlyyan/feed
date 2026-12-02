# 交接档案：当前完整状态

- **日期**：2026-12-02
- **状态**：四个阶段全部完成；可运行、可演示；18 个后端测试全部通过

## 一、运行拓扑

| 组件 | 位置 / 状态 |
|---|---|
| React 19 + Vite 前端 | `http://localhost:5173`，在后台运行 |
| FastAPI | `http://127.0.0.1:8010`，在后台运行 |
| PostgreSQL 18 | Docker 容器 `pgsql`，5432，运行中 |
| Redis 7 | Docker 容器 `redis`，6379，运行中 |
| Celery worker | 已启动，节点 `celery@a07817944e3a`，后台运行 |
| FFmpeg / ffprobe | Homebrew，9.1 |
| 存储 | 本机 `data/`，模拟对象存储 |

> 8000 端口被 `/Users/shirly/code/seen` 项目占用，本项目 API 固定用 8010；Vite 通过 `VITE_API_TARGET=http://localhost:8010` 代理。

## 二、功能状态

- 阶段 1：分片上传、秒传、断点续传、流式合并与 SHA-256 校验。
- 阶段 2：Celery + Redis 异步转码、1080p/720p/360p、faststart、进度、封面。
- 阶段 3：Feed 键集游标分页、HTTP Range 200/206/416、播放计数。
- 阶段 4：React 上传台 + 滑动 Feed；TikTok 式界面：
  - 底部导航：首页 / 朋友 / + / 消息 / 我；
  - 右侧操作栏：头像、点赞、评论、收藏、分享、音乐碟；
  - 可点击/拖动的底部进度条 + 当前时间/总时长；
  - 点击画面暂停/播放，右上角全局声音开关；
  - 后 2 条视频预加载 256 KB、滑动取消、LRU 最多 3 段；
  - 播放结束统一兜底重播。

社交按钮里点赞/收藏为前端本地状态，评论与底部导航部分为占位。

## 三、当前数据

- Feed 中有 **8 条**视频，全部 `ready`。
- 素材来自用户放在 `data/samples/` 的 `Download*.mp4`。
- 其中 2 条为 576×1024 竖屏。
- 真实 FFmpeg 转码，H.264 + AAC 立体声、faststart。
- 源视频短边为 540/576，当前档位规则只生成 **360p**，所以桌面端可能偏糊。
- 之前的 W3C BBB 5.1 声道视频在 Chrome 循环重播时会解码失败，已删除。

## 四、关键命令

```bash
# 扫描 data/samples 并真实转码（会清掉旧演示视频）
PYTHONPATH=src/backend uv run --project src/backend \
  python src/backend/scripts/seed_demo_videos.py --reset

# 全量测试
uv run --project src/backend pytest test/backend -v

# API
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --port 8010

# Celery worker
PYTHONPATH=src/backend uv run --project src/backend \
  celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo

# 前端
cd src/frontend
VITE_API_TARGET=http://localhost:8010 npm run dev
```

## 五、已知问题与下一步

1. **Celery worker 目前是后台进程**：本会话结束可能会停，需要按上面的命令重启；否则网页上传的新视频会停在“等待转码”。
2. 当前成品全部 360p：可在 `app/services/transcode_service.py` 的 `LADDER` 增加 480p 档位后重新导入。
3. 视频标题仍是 `Download (1)` 等文件名，可按需美化。
4. 目标 30 条素材，目前 8 条；用户提供文件后放入 `data/samples/` 再跑种子脚本即可。
5. 点赞/收藏/评论/朋友/消息/我 均未接后端，属于 UI 演示。
6. 文档里的默认 API 端口仍写作 8000，本机实际使用 8010。

## 六、验证证据

- `test-results/2026-12-02-stage2-transcode/pytest-with-ffmpeg.log`：18 passed。
- `test-results/2026-12-02-demo-samples/seed-user-videos.log`：8 条转码完成。
- `test-results/2026-12-02-demo-samples/verify-all-loops.log`：8 条循环无解码错误。
- `test-results/2026-12-02-stage4-frontend/feed-tiktok-bottomnav.png`：TikTok 式界面截图。

## 七、最近提交

- `2b2ecd6` feat: scan data/samples and run real ffmpeg transcode
- `59d2b37` feat: tiktok-style bottom nav, time display and scrubber
- `cf0971b` feat: tiktok-style action rail and seekable progress bar
- `aa05a0f` docs: sync tiktok-style player changes and evidence
