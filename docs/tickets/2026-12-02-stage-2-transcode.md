# Ticket：阶段 2 — Celery + Redis 异步 FFmpeg 转码

- **日期**：2026-12-02
- **状态**：代码完成，待 FFmpeg 安装后全量验证

## 目标
上传合并完成后异步触发 FFmpeg，生成多档位 MP4（faststart），回写元数据、进度与封面。

## 范围
- `video_renditions` 表
- Celery 实例（Redis 0 号库 broker、1 号库结果后端）
- `transcode_video` 任务与 `TranscodeService`
- ffprobe 元数据、档位选择（不上采样）、逐档转码、进度回写、封面抽帧
- `GET /api/videos/{video_id}` 查询转码状态
- 上传完成后投递任务，投递失败不回滚上传

## 不包含
- 转码任务重试策略与死信队列（后续可加）
- 任务进度通过 WebSocket 推送
- Range 分发（阶段 3）

## 验收标准
- 1280x720 源视频生成 720p / 360p 两档，不生成 1080p
- 每个成品 MP4 的 `moov` 位于 `mdat` 之前（faststart）
- 竖屏视频按短边（宽度）缩放，保持比例
- 损坏原文件时视频标记 `failed`，不产生虚假成品
- `GET /api/videos/{id}` 返回 `ready` 状态与档位列表

## 当前验证
- `pytest test/backend -v`：9 passed，3 skipped（依赖 ffmpeg/ffprobe 的用例跳过），退出码 0
- Redis 连通性 `PING` 成功，Celery 任务 `transcode_video` 注册成功
- 日志：`test-results/2026-12-02-stage2-transcode/`
