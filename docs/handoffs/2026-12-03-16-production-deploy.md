# 交接档案：生产部署完成

- **日期**：2026-12-03
- **状态**：线上可访问，播放与上传 CORS 均已验证

## 一、线上信息

| 项 | 值 |
|---|---|
| 访问地址 | `https://feed.astromew.com` |
| 服务器 | `43.135.144.9` |
| SSH 私钥 | `/Users/shirly/code/astro/info/astro.pem` |
| 代码仓库 | `git@github.com:shirlyyan/feed.git`（私有，master） |
| 服务器代码 | `~/code/feed` |
| 部署脚本 | `~/code/astro/astro_docker/deploy_feed.sh` |
| astro_docker | `git@github.com:shirlyyan/astro_docker.git` |

## 二、部署架构

- 复用 astro 的 `pgsql`、`redis`、`nginx`，未改动 astro 现有容器和配置。
- 新增容器：
  - `feed_api`（FastAPI，无宿主机端口）
  - `feed_worker`（Celery + FFmpeg）
  - `feed_web`（nginx，前端静态文件 + `/api`、`/media` 代理）
- 三个容器加入 `astro_docker_shared-network`。
- 入口：astro nginx `nginx/conf.d/feed.conf` → `feed_web:80` → `feed_api:8000`。
- 证书复用 Cloudflare Origin Certificate（`*.astromew.com`）。

## 三、数据与配置

- PostgreSQL：新建 `feed` 库和 `feed` 角色，从本地 `feed` 库 `pg_dump` 导入；线上 Feed 15 条。
- Redis：复用现有实例，feed 使用 8 号库（broker）和 9 号库（result），避开 astro 的 0/1。
- R2：`FEED_FILE_STORAGE=r2`；`deploy/.env` 内含 R2 密钥（600 权限，不入库）。
- R2 CORS：已在原 localhost 规则上追加 `https://feed.astromew.com` 和 `http://feed.astromew.com`。
- `deploy/.env` 不在仓库；样例见 `deploy/.env.example`。
- 数据库密码保存在服务器 `deploy/.env` 中，本地不保存。

## 四、发布方式

```bash
ssh -i /Users/shirly/code/astro/info/astro.pem ubuntu@43.135.144.9
cd ~/code/astro/astro_docker
./deploy_feed.sh
```

脚本行为：拉 `~/code/feed` master → `docker compose up -d --build` →
等 `feed_api` healthy → `nginx -t` → `nginx -s reload` → 通过
`Host: feed.astromew.com` 验证 `/health` 和 `/api/feed`。

## 五、已验证

- `https://feed.astromew.com/`：200，证书校验通过
- `/health`：`{"status":"ok"}`
- `/api/feed?limit=20`：15 条，全部 360p
- Playwright 真实播放：`readyState=4`、`currentTime>0`、TTFF 762 ms、0 卡顿、无控制台错误
- 预取：`预加载 2 段 · 512 KB`
- R2 OPTIONS 预检：204，`Access-Control-Allow-Origin: https://feed.astromew.com`
- `feed_worker` 已连接 Redis 8/9，FFmpeg 7.1.5
- `feed_api` 可读取 R2 对象（cover HEAD 62955 字节）
- `https://astromew.com` 仍为 200，astro 未受影响
- `deploy_feed.sh` 已完整复跑通过

## 六、注意事项

1. 线上 API 无鉴权，上传接口公开，仅适合演示。
2. `feed.astromew.com` 走 Cloudflare 代理；上传直传 R2，不经过 Cloudflare。
3. 服务器内存 3.6 GB，当前可用约 1.3 GB；转码为单 worker 串行，避免并发抢 CPU。
4. 修改前端/后端后，在服务器重新执行 `deploy_feed.sh` 即可。
5. 不要在服务器手改 `~/code/feed`，脚本使用 `git pull --ff-only`，有本地改动会失败。
6. 若要回收空间，可清理服务器旧镜像，但不要动 astro 的镜像。

## 七、移动端诊断（2026-12-03 追加）

- iPhone Safari 反馈：前 3–4 条能自动播放，之后暂停图标常驻且不再自动播放。
- 已上线修复：
  - 暂停图标只在“已经播放过且用户主动暂停”时显示，加载中不再显示。
  - 捕获 `play()` 拒绝原因，失败时显示“点击播放”，用用户手势重试。
  - `?debug=1` 面板：当前索引/标题、paused、readyState、muted、play 错误、最近事件、UA，可复制诊断信息。
- 待收集：用户在 iPhone 上面板的 `playError`、`active` 事件和声音/低电量模式状态。

### 根因与修复（2026-12-03）

用户 iPhone Safari 诊断面板显示：`soundOn=true`、`muted=false`、`playError.name=NotAllowedError`。
iPhone Safari 不允许**有声音的自动播放**；前几条在静音或用户手势下正常，开启声音后
下一条 `play()` 被拒绝，暂停图标常驻。

修复：`play()` 抛 `NotAllowedError` 且视频未静音时，自动设置 `muted=true`、
关闭全局声音开关、显示“已自动静音播放”并重试；静音仍失败才显示“点击播放”。
线上 WebKit 模拟验证通过：开启声音后滑动 → 自动静音播放，声音图标变 🔇，无卡顿。

## 八、仅保留 360p（2026-12-03）

- 用户决定：上传视频只生成 360p，不再生成 1080p/720p。
- `LADDER` 改为 `(("360p", 360, 800),)`；源短边小于 360 时仍按源短边生成一档，不上采样。
- 重新部署后 `feed_api` / `feed_worker` 均确认只启用 360p。
- 旧 worker 为新上传 `IMG_8862` 生成的 1080p/720p 记录与 R2 对象已清理，视频本身保留。
- 线上 16 条视频全部只有 360p。

## 九、后续可做

- 线上上传/转码全链路压测（会产生测试视频，需清理）
- API 鉴权、上传频率限制
- HLS/fMP4 实验分支
- 监控：容器健康、Celery 队列长度、CDN 命中率
