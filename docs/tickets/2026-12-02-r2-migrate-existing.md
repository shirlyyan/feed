# Ticket：迁移现有本地视频到 R2

- **日期**：2026-12-02
- **状态**：已完成

## 目标
把数据库里仍指向本地磁盘的 12 条视频迁移到 R2，并让后续种子导入在 `FEED_FILE_STORAGE=r2` 时直接写 R2。

## 已完成
- 新增 `src/backend/scripts/migrate_local_to_r2.py`
  - 上传原始视频、所有 ready 档位、封面到 R2
  - 更新 DB 路径为 `r2://bucket/key`
  - 幂等，已是 R2 的视频跳过
  - 默认保留本地副本，可加 `--delete-local`
- 修改 `src/backend/scripts/seed_demo_videos.py`
  - R2 模式下源视频直接上传 R2，再调用 TranscodeService
  - `--reset` 同时删除 R2 对象
- 迁移结果：12 条迁移，1 条本来就是 R2，0 条缺失

## 验证
- DB：13 条视频，本地路径 0，R2 路径 13
- R2：13 个 original、13 个 rendition、13 个 cover 全部存在
- Feed：13 条，非 R2 播放/封面 URL 0
- 日志：`test-results/2026-12-02-s3-b4-migrate/verify.log`

## 备注
- 本地 `data/` 副本仍保留，可作回退；需要释放空间时可另行清理。
- 后续新增素材：放入 `data/samples/`，运行种子脚本即可直接进 R2。
