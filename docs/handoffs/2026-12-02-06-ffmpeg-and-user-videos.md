# 交接档案：FFmpeg 就绪与新素材导入

- **日期**：2026-12-02
- **状态**：FFmpeg 9.1 已安装；用户新素材已导入 Feed；阶段 2 测试全通过

## 已完成

- FFmpeg / ffprobe 本机可用（Homebrew，9.1）。
- 删除旧 5 条演示视频的数据库记录与存储文件。
- 用户把 8 条新视频放到 `data/samples/`，全部为 H.264 + AAC 立体声，其中 2 条竖屏 576×1024。
- 重写 `src/backend/scripts/seed_demo_videos.py`：
  - 自动扫描 `data/samples/` 下的 mp4/m4v/mov；
  - ffprobe 读取元数据，ffmpeg volumedetect 跳过无音轨/静音文件；
  - `--reset` 清理旧演示视频与存储；
  - 调用真实 `TranscodeService` 转码，写入 `videos` / `video_renditions`。
- 执行导入：8 条全部 `ready`，各生成 1 个 360p 成品（源短边 540/576，不上采样）。
- 验证循环：8 条视频逐条测试，均无解码错误。
- 全量测试：18 passed（含阶段 2 的 3 个真实转码用例）。

## 当前 Feed

8 条新视频，标题来自文件名 `Download*`；播放正常。两处待优化：

- 所有成品为 360p，横屏在桌面端偏糊；可在 `LADDER` 中增加 480p 档位。
- 标题还是 `Download (1)` 这类文件名，可按需改成更友好的标题。

## 关键命令

```bash
# 重新导入/转码 data/samples
PYTHONPATH=src/backend uv run --project src/backend \
  python src/backend/scripts/seed_demo_videos.py --reset

# 测试
uv run --project src/backend pytest test/backend -v

# API / Worker / 前端
uv run --project src/backend uvicorn app.main:app --app-dir src/backend --port 8010
PYTHONPATH=src/backend uv run --project src/backend celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo
cd src/frontend && VITE_API_TARGET=http://localhost:8010 npm run dev
```

## 下一步

1. 如果现有视频偏糊，增加 480p 档位并重新导入。
2. 清理/美化视频标题。
3. 继续凑够 30 条素材（用户提供文件后直接放进 `data/samples/` 再跑脚本）。
