# Ticket：生产级流式 SHA-256

- **日期**：2026-12-02
- **状态**：已完成

## 目标
把前端整文件 `crypto.subtle.digest` 改为 Web Worker + hash-wasm 流式增量哈希，控制内存峰值、避免阻塞主线程，并保留秒传/续传行为。

## 范围
- `hash.worker.js`：按 4 MB 分块增量计算，上报进度
- `hashClient.js`：Worker 封装、进度转发、AbortController 取消
- `UploadTab.jsx`：哈希阶段显示真实百分比，取消时终止 Worker
- 文档同步：架构、模块说明、性能与核心设计

## 验收标准
- 前端算出的 SHA-256 与 `shasum -a 256` 一致
- 46 MB 文件哈希期间页面不阻塞，进度可见
- 秒传仍返回既有 `video_id`，不产生新记录
- 取消上传可以终止哈希 Worker
- `npm run build` 通过

## 验证结果
- 46,286,365 字节文件：
  - 前端 hash：`283ae4cd…ac3905`
  - `shasum -a 256`：`283ae4cd…ac3905`
  - 一致
- `/api/uploads/check` 返回 `mode=instant`
- 上传台显示秒传命中，随后显示视频已就绪
- 构建成功，Worker 产物 `hash.worker-*.js` 正常生成
- 日志：`test-results/2026-12-02-stage4-frontend/stream-hash-check-final.log`
