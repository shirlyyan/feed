# 交接档案：当前完整状态（R2 + Cloudflare CDN）

- **日期**：2026-12-02
- **状态**：可直接继续开发；13 条视频全部从 R2 经 Cloudflare CDN 播放
- **最新提交**：`e034d7e`

## 一、快速恢复

新 session 先读：

1. `CLAUDE.md`
2. `docs/architecture.md`
3. 本文件

当前所有服务在运行：

| 服务 | 地址 / 状态 |
|---|---|
| FastAPI | `http://127.0.0.1:8010` |
| Vite | `http://localhost:5173` |
| Celery worker | 运行中，已连接 Redis |
| PostgreSQL | Docker `pgsql`，`feed` 库 |
| Redis | Docker `redis` |
| CDP Chrome | `127.0.0.1:9333`，已登录 Cloudflare |

## 二、存储与 CDN

- `FEED_FILE_STORAGE=r2`
- R2 桶：`feed-demo`
- 自定义域名：`https://feed-cdn.astromew.com`
- `FEED_R2_PUBLIC_DEV_DOMAIN=https://feed-cdn.astromew.com`
- Feed 播放/封面使用稳定 CDN URL，**不带预签名 query**
- 上传仍使用 R2 Multipart 预签名 PUT（只在上传期间使用）
- Cache Rule：`http.host eq "feed-cdn.astromew.com"`，Edge TTL 30 天、Browser TTL 1 天
- 对象带 `Cache-Control: public, max-age=31536000, immutable`
- 已验证 GET/Range：`cf-cache-status: HIT`

### 当前数据

- 13 条视频，13 条全部 `r2://`
- 视频内容、转码成品、封面均在 R2
- 本地 `data/` 副本仍保留，但数据库已不引用

## 三、Cloudflare 凭证（不要打印/提交）

- API Token 名称：`feed-r2-cdn`
- 权限：Workers R2 Storage Edit + Cache Rules Edit
- 有效期到 2027-12-02
- 存放：
  - `src/backend/.env` 的 `FEED_CLOUDFLARE_API_TOKEN`、`FEED_CLOUDFLARE_ACCOUNT_ID`、`FEED_CLOUDFLARE_ZONE_ID`
  - `~/.config/cloudflare/feed-r2-cdn.token`（600 权限）
- `.env` 已被 git 忽略，权限 600
- 若 token 曾在终端明文出现，建议轮换后同步更新上述两处

## 四、已登录浏览器（CDP）

用于操作需要登录的网站，例如 Cloudflare Dashboard：

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --remote-debugging-port=9333 \
  --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$HOME/.chrome-automation" \
  --no-first-run --no-default-browser-check
```

连接：

```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9333")
    ctx = browser.contexts[0]
    page = ctx.pages[0]
```

- 这是**真实 Chrome**，不是 Playwright 启动的自动化浏览器，Google 登录不会被判“不安全”
- 登录态保存在 `~/.chrome-automation`，可复用
- 不要用 Playwright 直接打开用户的默认 Chrome 配置：macOS TCC 会拒绝访问 `SingletonLock`
- 端口仅绑定 127.0.0.1

## 五、当前架构

- 上传：FastAPI check → R2 Multipart 预签名 → 浏览器直传 → complete 提交 ETag
- 合并校验：服务端读取 R2 对象流式复算 SHA-256
- 转码：Celery worker 从 R2 下载原片 → FFmpeg → 成品/封面上传 R2
- 播放：Feed 返回 `feed-cdn.astromew.com` 公共 URL → Cloudflare CDN → R2
- 本地模式仍保留：`FEED_FILE_STORAGE=local` 可回退

## 六、已知限制

1. 当前只生成 360p（源短边 540/576，档位只有 1080/720/360）
2. 没有 HLS/ABR，播放是 MP4 + Range
3. `usePreload` 的 256 KB 只预热/记账，没有直接作为 `<video>` 源
4. 下一条视频 `preload="metadata"`，滑动时首帧可能还要等
5. 没有 TTFF/卡顿率埋点
6. 自定义域名公开访问，私密内容需要 CDN 签名/Worker 鉴权

## 七、下一步建议

### P0（优先）
- 加 CDN `preconnect` / `dns-prefetch`
- 下一条视频 `preload="auto"`，或离屏 video 预热
- 转码档位增加 480p
- 用 Playwright 在限速下测首帧/卡顿

### P1
- FFmpeg 输出 HLS/fMP4 + hls.js/MSE
- ABR、2–4 秒分片、GOP 对齐
- CDN 缓存 `.m3u8` / `.m4s` / `.ts`
- 预加载下一条 manifest + 首个分片

### 数据清理/素材
- 本地 `data/` 副本可确认后删除
- 标题还是 `Download (1)` 等文件名
- 目标 30 条素材，目前 13 条
- **不要随意跑 `seed_demo_videos.py --reset`**：它会删除全部视频和 R2 对象，包括你上传的 `Download (6)`

## 八、验证命令

```bash
# 健康与 Feed
curl http://127.0.0.1:8010/health
curl "http://127.0.0.1:8010/api/feed?limit=5"

# 测试
uv run --project src/backend pytest test/backend -v

# 缓存验证（GET，不要用 curl -I）
curl -s -o /dev/null -D - "https://feed-cdn.astromew.com/transcoded/<id>/360p.mp4" \
  | grep -iE 'HTTP/|cache-control|cf-cache-status|age'
```

## 九、最近提交

- `e034d7e` feat: serve R2 media through Cloudflare CDN
- `ca229ad` feat: migrate existing videos to R2 and make seed R2-aware
- `8d9b8d2` feat: transcode and play R2 objects with presigned URLs
- `fc38ee2` feat: direct presigned upload to R2 from browser
- `a44eedd` feat: add local/R2 storage switch with multipart presigned uploads
