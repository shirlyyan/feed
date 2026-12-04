# 演示视频素材

## 1. 当前导入流程

把视频文件放进 `data/samples/`（支持 `.mp4` / `.m4v` / `.mov`），然后在仓库根目录执行：

```bash
PYTHONPATH=src/backend uv run --project src/backend \
  python src/backend/scripts/seed_demo_videos.py --reset
```

脚本做的事：

1. `--reset` 删除数据库里所有旧演示视频，并清理本地文件和 R2 对象；
2. 扫描 `data/samples/`，用 `ffprobe` 读取时长、分辨率、音轨；
3. 用 `ffmpeg volumedetect` 检查实际音量，没有音轨或低于 `-60 dB` 的静音文件跳过；
4. 按文件 SHA-256 去重，原始文件按存储模式处理：
   - `local`：复制到 `data/originals/{video_id}/original.mp4`
   - `r2`：上传 `originals/{video_id}/original.mp4`
5. 调用真实的 `TranscodeService`：FFmpeg 转码（当前 360p）、AAC 立体声、faststart、封面；
6. 写入 `videos` 与 `video_renditions`，状态为 `ready`，刷新 Feed 即可看到。

不加 `--reset` 时只补新增文件，已存在的哈希会跳过。

## 2. 当前素材

`data/samples/` 下是本机素材，`data/` 已被 git 忽略。当前有 8 条 H.264 + AAC 立体声视频，其中 2 条为 576×1024 竖屏。

> 素材文件名、数量以实际目录为准；不要提交 `data/` 到 git。

## 3. 档位说明

当前 `LADDER` 只配置了 **360p**，所以所有源视频都只生成 360p。

代码结构支持多档位：在 `app/services/transcode_service.py` 的 `LADDER` 中增加
`("720p", 720, 2000)`、`("1080p", 1080, 4000)` 即可，仍按短边过滤、不上采样。

- 源视频短边 ≥ 目标高度：生成该档；
- 源视频比最低档还小：按源短边生成一档，避免上采样。

## 4. 关于旧素材

之前 W3C 的 Big Buck Bunny 预告片是 5.1 声道 AAC，Chrome 循环重播时会在第二次解码报 `PIPELINE_ERROR_DECODE` 并暂停。该文件和对应记录已移除。

新流程生成的成品统一为 H.264 main + AAC 立体声 96 kbps，已验证 8 条视频循环播放无解码错误。

## 5. 验证

```bash
uv run --project src/backend pytest test/backend -v
```

当前结果：19 passed（含 Alembic 基线迁移冒烟测试）。
