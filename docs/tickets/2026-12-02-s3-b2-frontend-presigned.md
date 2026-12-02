# Ticket：S3/R2 B2 — 前端预签名直传

- **日期**：2026-12-02
- **状态**：B2 已完成；B3 转码读写 R2、B4 预签名播放待做

## 目标
R2 模式下，浏览器直接 PUT 到预签名 URL，不再把分片传给 FastAPI；读取 ETag 后在 complete 中回传。

## 已完成
- `api.js` 新增 `presignPart`
- `uploader.js` 新增 `uploadPartToUrl`：XHR PUT 到 R2，读取响应头 `ETag`
- `UploadTab.jsx` 根据 `check.storage` 分支：
  - local：继续走原服务端分片接口
  - r2：逐片请求预签名 URL → 直传 R2 → 收集 ETag
- `complete` 在 R2 模式下提交 `{parts:[{part_number, etag}]}`
- 后端 `_complete_r2` 续传时把客户端 ETag 与 R2 `ListParts` 结果合并
- R2 CORS 增加 5174 测试端口

## 验收结果
- 真实浏览器（430×932）+ 真实 R2：
  ```text
  POST /api/uploads/check                 200
  POST /api/uploads/{id}/parts/1/presign  200
  PUT  r2.cloudflarestorage.com           200
  POST /api/uploads/{id}/complete         200
  ```
- 上传台显示：`上传完成，等待 Celery 转码…`，进度 100%
- 浏览器控制台无错误
- 本地模式回归：18 passed
- 前端构建通过
- 日志：`test-results/2026-12-02-s3-b2/`

## 说明
- 测试时关闭了 `FEED_ENABLE_TRANSCODE_DISPATCH`，所以视频停在 `uploaded`；B3 完成后会进入真实转码。
- 当前 `.env` 仍是 `FEED_FILE_STORAGE=local`，不影响现有演示。
