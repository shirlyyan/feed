# 交接档案：前端流式哈希完成

- **日期**：2026-12-02
- **状态**：已完成并验证

## 已完成

- 前端哈希从整文件 `crypto.subtle.digest` 改为：
  - `hash.worker.js`：hash-wasm 增量 SHA-256，4 MB 分块；
  - `hashClient.js`：Worker 封装、进度回调、取消；
  - `UploadTab.jsx`：哈希阶段显示百分比，取消时终止 Worker。
- 保留 `hash.js` 兼容导出。
- 上传台秒传提示不再被“转码完成”立即覆盖。
- 前端构建通过，Worker 单独打包。
- 文档已同步：`docs/architecture.md`、`docs/assignment/02-modules.md`、`04-core-design.md`、`05-performance.md`。

## 验证证据

- 46,286,365 字节文件前端哈希与 `shasum -a 256` 完全一致。
- `check` 返回 `mode=instant`，复用既有 `video_id`。
- 日志：`test-results/2026-12-02-stage4-frontend/stream-hash-check-final.log`
- 构建日志：`test-results/2026-12-02-stage4-frontend/build-stream-hash-2.log`

## 注意事项

- 新增 `hash-wasm` 依赖后，Vite 首次会优化依赖并自动重载；如果页面在优化期间打开可能短暂失败，刷新即可。
- 取消上传会 `worker.terminate()`，内存和哈希状态随即释放。
- 服务端合并时仍会复算 SHA-256，客户端哈希只用于秒传/续传判断。

## 下一步

1. 转码档位增加 480p，改善 576p 源在桌面端的清晰度。
2. 清理/美化视频标题。
3. 补齐到 30 条素材。
4. Celery worker 常驻与失败重试。
