# Ticket：S3/R2 B3-B4 — 转码读写 R2与预签名播放

- **日期**：2026-12-02
- **状态**：已完成并真实联调

## 目标
转码 worker 支持 R2 原片与成品；Feed 返回 R2 预签名播放/封面 URL，浏览器直接从 R2 Range 播放。

## B3：转码
- `TranscodeService` 检测 `r2://` URI：
  - 从 R2 下载原片到临时目录
  - 本地 FFmpeg 转码
  - 成品上传 `transcoded/{video_id}/{quality}.mp4`
  - 封面上传 `covers/{video_id}.jpg`
- `videos.original_path`、`video_renditions.file_path`、`videos.cover_path` 存 `r2://bucket/key`
- 本地路径逻辑保持不变

验证：
- 上传 576×1024 测试视频 → 转码 ready
- R2 存在 original、360p、cover 三个对象
- 测试数据已清理
- 日志：`test-results/2026-12-02-s3-b3/r2-b3-e2e.log`

## B4：播放
- Feed 对 `r2://` 路径生成预签名 GET URL
- `/media/videos/...` 和 `/media/covers/...` 遇到 R2 路径返回 307 到预签名 URL（兼容旧链接）
- 浏览器 Range 验证：206 + `Content-Range`
- 封面：200 + `image/jpeg`
- 浏览器 CORS Range：206，长度 1024
- 完整 UI：网页上传 → R2 直传 → Celery 转码 → Feed 预签名播放，控制台无错误
- 截图：`test-results/2026-12-02-s3-b3/full-r2-feed.png`

## 当前配置
- `src/backend/.env`：`FEED_FILE_STORAGE=r2`
- local 模式仍可通过改回 `local` 回退
- 主 API 8010、Celery worker 已按新代码重启
- 现有 8 条本地视频继续通过 `/media` 播放，新上传走 R2
