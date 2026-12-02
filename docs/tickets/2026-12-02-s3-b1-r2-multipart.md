# Ticket：S3/R2 B1 — 后端 Multipart 与预签名分片

- **日期**：2026-12-02
- **状态**：B1 已完成；B2 前端直传、B3 转码读写 R2、B4 预签名播放待做

## 目标
按照 astro 项目的 `FILE_STORAGE=local|cdn` 思路，为 feed 增加 `FEED_FILE_STORAGE=local|r2` 切换，并实现 R2 Multipart 上传后端。

## 已完成
- 配置：
  - `FileStorageEnum`：`local` / `r2`
  - `.env` 固定从 `src/backend/.env` 读取
  - R2 参数：account、access key、secret、bucket、presign 过期时间、哈希校验开关
- 新增 `app/services/r2_storage.py`：
  - CreateMultipartUpload / presign upload_part / ListParts / Complete / Abort
  - head / stream_sha256 / download / upload / presign_get / delete
- `upload_sessions` 增加 `r2_upload_id`、`r2_key`，启动时 `ALTER TABLE IF NOT EXISTS`
- 上传接口：
  - `POST /api/uploads/{id}/parts/{n}/presign`
  - `complete` 支持 `{parts:[{part_number, etag}]}`
  - `GET /api/uploads/{id}` 在 R2 模式调用 ListParts
- local 模式保持原逻辑；R2 模式禁止走服务端分片接口

## 验收结果
- 本地回归：18 passed
- 真实 R2 端到端：
  - check 返回 `mode=new, storage=r2`
  - 预签名 PUT 成功，拿到 ETag
  - complete 成功，服务端流式复算 SHA-256 一致
  - 再次 check 返回 `mode=instant`
  - 测试数据已清理
- 日志：`test-results/2026-12-02-s3-b1/`
- R2 bucket：`feed-demo`，CORS 已允许 localhost:5173 的 GET/HEAD/PUT 并暴露 ETag

## 待做
- B2：前端直接 PUT 到预签名 URL，读取 ETag，complete 提交 parts
- B3：转码 worker 从 R2 下载原片、成品上传 R2
- B4：Feed/播放使用预签名或 CDN URL，预加载 CORS
- 当前 `.env` 仍是 `FEED_FILE_STORAGE=local`，B2-B4 完成后再切 `r2`
