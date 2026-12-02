# Ticket：Cloudflare CDN 自定义域名与 API Token

- **日期**：2026-12-02
- **状态**：已完成

## 目标
播放不再使用预签名 URL，改走 Cloudflare 自定义域名 + 缓存；同时创建一个可复用的 Cloudflare API Token。

## 已完成
- 创建 API Token `feed-r2-cdn`
  - Workers R2 Storage: Edit
  - Cache Rules: Edit（限定 astromew.com）
  - 1 年有效期，验证 active
  - 保存到 `src/backend/.env` 和 `~/.config/cloudflare/feed-r2-cdn.token`（600 权限）
- `feed-cdn.astromew.com` 绑定到 R2 桶 `feed-demo`，SSL/ownership 已 active
- 配置 Cache Rule：
  - 条件：`http.host eq "feed-cdn.astromew.com"`
  - Edge TTL 30 天，Browser TTL 1 天
- 给现有 39 个 R2 对象回填：
  - `Cache-Control: public, max-age=31536000, immutable`
- `R2Storage` 新上传/转码自动带 Cache-Control
- Feed 设置：
  ```bash
  FEED_R2_PUBLIC_DEV_DOMAIN=https://feed-cdn.astromew.com
  ```
  Feed 播放/封面 URL 变为稳定公共域名，不再有预签名 query。

## 验证
- Feed URL：`https://feed-cdn.astromew.com/transcoded/.../360p.mp4`，无 query
- GET：200，`cf-cache-status: HIT`，`age` 增长
- Range：206，`cf-cache-status: HIT`
- 浏览器 CORS Range：206
- 本地回归：18 passed

## 备注
- 播放已去掉预签名；**上传仍使用预签名 PUT**（只在上传瞬间使用）。
- 自定义域名是公开访问；私密视频不能直接使用。
- Token 若曾在终端/日志中明文出现，建议在 Cloudflare 轮换一次。
