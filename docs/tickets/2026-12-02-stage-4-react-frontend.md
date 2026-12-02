# Ticket：阶段 4 — React 上传台与滑动 Feed

- **日期**：2026-12-02
- **状态**：代码与作业文档完成，待 FFmpeg 端到端联调

## 目标
实现单一 React 应用的双 Tab 界面：分片上传台与全屏滑动 Feed，并在播放端完成预加载、取消与 LRU 缓存。

## 范围
- Vite + React 19，开发期代理 `/api`、`/media`
- 上传台：文件选择/拖拽、SHA-256、秒传/续传判定、分片上传进度、合并、转码状态轮询
- Feed：全屏 `scroll-snap` 滑动、IntersectionObserver 判定当前项、静音自动播放、播放计数
- 预加载：后 2 条视频各取前 256 KB Range，最多缓存 3 段；滑动时 abort 旧请求
- 预加载统计：已缓存段数、已取消次数、缓存字节数
- 5 项作业文档与 README 索引

## 不包含
- MSE/HLS 直接从部分字节起播
- 真实视频的端到端联调（等 FFmpeg 安装完成）

## 验收标准
- `npm run build` 成功，无编译错误
- 上传台能展示哈希、上传、合并、转码各阶段状态
- Feed 一次只播放当前 slide，滑动后自动切换
- 快速连续滑动时，上一轮预加载请求被取消
- 预加载 LRU 不超过 3 段

## 当前验证
- `npm run build`：成功，41 modules transformed
- 后端回归：15 passed，3 skipped（FFmpeg 相关），退出码 0
- 作业文档：`docs/assignment/01-05` 与根目录 `README.md`
- 日志：`test-results/2026-12-02-stage4-frontend/`
