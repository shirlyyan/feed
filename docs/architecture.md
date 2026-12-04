# 系统架构与目录结构说明

#### 一、目录结构映射（当前阶段 4）

```text
feed/
├── CLAUDE.md                          # AI 研发规范与验证门禁
├── pytest.ini                         # pytest 根配置（pythonpath=src/backend）
├── docs/
│   ├── spec.md                        # 需求规格（SSOT）
│   ├── architecture.md                # 本文件
│   ├── tickets/                       # 垂直切片任务单
│   └── handoffs/                      # 跨窗口交接档案
├── src/
│   ├── backend/
│   │   ├── pyproject.toml             # uv 依赖与 Python 3.12
│   │   ├── alembic.ini                # Alembic 配置
│   │   ├── migrations/                # 迁移脚本（env.py + versions/）
│   │   ├── .env.example               # 环境变量样例
│   │   └── app/
│   │       ├── main.py                # FastAPI 入口、CORS
│   │       ├── config.py              # FEED_* 环境配置
│   │       ├── db.py                  # Engine / Session / Base
│   │       ├── deps.py                # Storage 依赖注入
│   │       ├── celery_app.py          # Celery 实例
│   │       ├── api/
│   │       │   ├── uploads.py         # 上传路由与 HTTP 错误映射
│   │       │   ├── videos.py          # 视频详情、播放计数
│   │       │   ├── feed.py            # Feed 游标分页
│   │       │   └── media.py           # MP4 / 封面分发与 Range
│   │       ├── models/
│   │       │   ├── video.py           # videos 表
│   │       │   ├── upload.py          # upload_sessions / upload_parts
│   │       │   └── rendition.py       # video_renditions
│   │       ├── schemas/
│   │       │   ├── upload.py
│   │       │   ├── video.py
│   │       │   └── feed.py
│   │       ├── services/
│   │       │   ├── storage.py         # 本地目录模拟对象存储
│   │       │   ├── r2_storage.py      # Cloudflare R2 / S3 兼容封装
│   │       │   ├── upload_service.py  # 秒传 / 续传 / 合并
│   │       │   ├── transcode_service.py # ffprobe / ffmpeg / 进度
│   │       │   ├── range.py           # Range 头解析
│   │       │   └── feed_cursor.py     # 游标编解码
│   │       └── tasks/transcode.py     # Celery 转码任务
│   └── frontend/
│       ├── package.json               # React 19 + Vite
│       ├── vite.config.js             # /api、/media 代理到 8000
│       ├── index.html
│       └── src/
│           ├── main.jsx
│           ├── App.jsx                # Feed/上传页与底部导航切换
│           ├── api.js                 # 后端请求封装
│           ├── styles.css
│           ├── components/
│           │   ├── UploadTab.jsx      # 选择/哈希/分片/进度/转码状态
│           │   ├── FeedTab.jsx        # 全屏滑动容器 + IntersectionObserver
│           │   └── VideoSlide.jsx     # 播放/暂停、进度与时间、右侧操作栏
│           ├── hooks/
│           │   ├── useFeed.js         # 游标无限加载
│           │   ├── usePreload.js      # 预加载 + LRU + 取消
│           │   └── useVideoStatus.js  # 轮询转码状态
│           └── lib/
│               ├── hash.js            # 兼容导出
│               ├── hashClient.js      # Worker 封装与取消
│               ├── hash.worker.js     # hash-wasm 流式 SHA-256
│               ├── uploader.js        # XHR 分片上传与进度
│               ├── lru.js             # 预加载字节 LRU
│               ├── preload.js         # Range 预加载 256 KB
│               ├── cdn.js             # CDN preconnect / dns-prefetch
│               ├── playbackMetrics.js # TTFF 与卡顿埋点
│               └── playback.js        # 播放档位选择（含弱网降档）
├── scripts/
│   └── measure_playback.py            # 弱网 Playwright 首帧/卡顿测量
├── test/backend/                      # pytest 用例与夹具
├── test-results/                      # 测试与冒烟日志归档
└── data/                              # 运行时数据（git 忽略）
```

#### 二、各核心模块职责

| 模块 | 职责 | 关键点 |
|---|---|---|
| `api/uploads.py` | 暴露 HTTP 接口 | 只做参数解析、调用 Service、领域异常转 HTTP |
| `services/upload_service.py` | 上传业务编排 | 秒传/续传判定、分片校验、合并、哈希校验、写视频表 |
| `services/storage.py` | 本地存储抽象 | 原子写分片、顺序合并、相对路径存储；后续可替换为 S3/OSS |
| `models/upload.py` | 上传会话与分片 | 唯一约束保证分片幂等 |
| `models/video.py` | 视频主表 | `file_hash` 唯一，秒传依据 |
| `db.py` / `deps.py` | 数据库与依赖 | 测试中可覆盖 DB 与存储根目录 |

#### 三、数据库表（PostgreSQL 18）

- **`videos`**：id、title、file_hash（UNIQUE）、original_path、original_size、status、duration_ms/width/height/cover_path（阶段 2 回填）、play_count、created_at、updated_at。
- **`upload_sessions`**：id、file_hash、file_name、file_size、chunk_size、total_chunks、status（active/merging/completed/failed/aborted/expired）、video_id、r2_upload_id、r2_key、expires_at、时间戳；索引 `(file_hash, file_size, status)`。
- **`upload_parts`**：upload_id、part_number、size、sha256、storage_path；唯一约束 `(upload_id, part_number)`，重复上传即覆盖。

> 已上传片数不单独存字段，一律从 `upload_parts` 聚合，避免派生数据不一致。

**迁移（Alembic）**：

- 迁移目录：`src/backend/migrations/versions/`
- 配置：`src/backend/alembic.ini`；连接串由 `migrations/env.py` 从 `FEED_DATABASE_URL` 读取
- 执行：`uv run --project src/backend alembic upgrade head`
- 应用启动不再建表；Docker 镜像启动时先执行迁移，成功后才启动 API
- 基线迁移已覆盖四张表；已有 `feed` 库通过 `alembic stamp head` 标记，不重复建表

#### 四、接口契约（阶段 1）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/uploads/check` | 返回 `instant`（秒传）/ `resume`（续传）/ `new`（新会话） |
| POST | `/api/uploads/{upload_id}/parts/{part_number}` | 上传单片，multipart 字段名 `file` |
| POST | `/api/uploads/{upload_id}/complete` | 校验分片齐全与整体 SHA-256，落盘并写 `videos` |
| GET | `/api/uploads/{upload_id}` | 查询会话状态与已上传片号 |
| DELETE | `/api/uploads/{upload_id}` | 中止上传并清理临时分片 |

`check` 请求体：`{file_hash, file_name, file_size}`；分片默认 5 MB，片号从 1 开始，最后一片可小于切片大小。

#### 五、上传到落盘的数据流

1. 客户端用 Web Worker + hash-wasm 流式计算整文件 SHA-256，调用 `check`。
2. 服务端按 `videos.file_hash` 判断秒传；否则找同 hash + 同大小的活跃会话判断续传；都没有则新建会话。
3. 客户端按服务端下发的 `chunk_size` 切片，逐片上传；服务端校验片号与每片字节数，原子写入临时目录并 upsert 分片记录。
4. 客户端调用 `complete`；服务端行锁把会话置为 `merging`。
5. 校验片号齐全、分片总大小等于声明大小。
6. 按片号顺序合并到 `merged.tmp`，边合并边计算 SHA-256。
7. 摘要与客户端声明不一致：会话置 `failed`、清理临时文件、返回 400。
8. 一致：原子移动到 `originals/{video_id}/original.mp4`，插入 `videos`，会话置 `completed`，清理分片目录。

#### 六、存储路径与 local/R2 切换

通过 `FEED_FILE_STORAGE=local|r2` 选择存储后端，和 astro 项目的 `FILE_STORAGE` 同一思路。默认 `local`，配置在 `src/backend/.env`。

**local 模式**

```text
data/
├── uploads/{upload_id}/{part_number}.part   # 临时分片
├── uploads/{upload_id}/merged.tmp           # 合并临时文件
├── originals/{video_id}/original.mp4        # 校验通过的原始视频
├── transcoded/{video_id}/{quality}.mp4
└── covers/{video_id}.jpg
```

数据库存相对路径（如 `originals/{id}/original.mp4`）。

**R2 模式**

- 对象 key：`originals/{upload_id}/original.mp4`、`transcoded/{video_id}/{quality}.mp4`、`covers/{video_id}.jpg`
- 数据库存 `r2://{bucket}/{key}` URI
- 转码：worker 从 R2 下载原片到临时目录 → FFmpeg 转码 → 成品/封面上传 R2
- 播放：Feed 生成预签名 GET URL；`/media` 路由对 R2 路径 307 重定向，兼容旧链接
- 上传走 R2 Multipart + 预签名分片 URL：
  1. `check` 返回 `storage=r2` 和 `upload_id`；
  2. 前端对每个缺失分片请求 `POST /api/uploads/{id}/parts/{n}/presign`；
  3. 浏览器直接 `PUT` 到 R2，读取响应头 `ETag`；
  4. `complete` 提交 `{parts:[{part_number, etag}]}`，服务端与 `ListParts` 合并后完成 Multipart；
  5. 服务端流式读取对象复算 SHA-256。
- 播放 URL：配置 `FEED_R2_PUBLIC_DEV_DOMAIN` 后返回稳定 CDN 地址，如 `https://feed-cdn.astromew.com/...`；未配置时回退预签名 GET
- CDN：Cloudflare 自定义域名 + Cache Rule（Edge TTL 30 天、Browser TTL 1 天），R2 对象带 `Cache-Control: public, max-age=31536000, immutable`；GET/Range 均验证 `cf-cache-status: HIT`
- 现有本地视频可用 `scripts/migrate_local_to_r2.py` 迁移；种子脚本在 r2 模式下直接上传源视频到 R2
- 本地模式仍保留，面试演示不依赖网络

#### 七、阶段 2：异步转码

**模块**

| 模块 | 职责 |
|---|---|
| `app/celery_app.py` | Celery 实例，Redis 0 号库作 broker、1 号库存结果 |
| `app/tasks/transcode.py` | `transcode_video` 任务，自建 DB 会话调用转码服务 |
| `app/services/transcode_service.py` | ffprobe 元数据、档位选择、ffmpeg 转码、进度回写、封面 |
| `app/models/rendition.py` | `video_renditions` 表 |
| `app/api/videos.py` | `GET /api/videos/{id}` 查询转码进度 |

**档位策略**

- 基准为短边：横屏按高度缩放，竖屏按宽度缩放，保持宽高比。
- 档位：当前只生成 360p（800 kbps，2026-12-03 用户决定）；源短边小于 360 时按源短边生成一档，避免上采样。1080p/720p 档位代码仍可扩展，但默认不启用。
- 每档输出 `data/transcoded/{video_id}/{quality}.mp4`，使用 `-movflags +faststart` 把 moov 前置。
- 封面从最高档成品抽帧，存 `data/covers/{video_id}.jpg`。

**转码流程**

1. 上传 `complete` 提交视频后，投递 `transcode_video(video_id)`；投递失败只记日志，不回滚上传。
2. worker 读取 `videos.original_path`，用 ffprobe 获取时长与分辨率，回填 `videos` 并置 `transcoding`。
3. 计算档位，为每档建/重置 `video_renditions` 行（processing，progress=0）。
4. 逐档执行 ffmpeg，解析 `-progress` 的 `out_time_us` 回写进度（每 5% 落库一次）。
5. 成功档位置 `ready`，记录实际宽高、文件大小、完成时间；单档失败只标记该档 `failed`。
6. 至少一档成功则视频置 `ready` 并生成封面；全部失败置 `failed`。
7. 失败信息截断后存入 `video_renditions.error`，便于排查。

**关键取舍**

- 单个 worker 顺序处理档位，避免多个 ffmpeg 同时抢满 CPU。
- `*.tmp.mp4` 成功后再原子改名，播放/分发不会读到半成品。
- 转码与 Web 请求解耦，上传接口不被长耗时任务阻塞。

#### 八、阶段 3：Feed 与流式分发

**Feed 接口**

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/feed?cursor=&limit=` | 只返回 `ready` 且至少有一个 `ready` 成品的视频 |
| POST | `/api/videos/{id}/play` | 播放计数原子自增 |
| GET | `/media/videos/{id}/{quality}.mp4` | MP4（当前 360p），支持 Range |
| GET | `/media/covers/{id}.jpg` | 封面 |

- 排序：`created_at DESC, id DESC`；游标携带上一页最后一条的 `(created_at, id)`，用键集分页避免 OFFSET 深翻。
- 每页多查 1 条判断 `has_more`，返回 `next_cursor`；非法游标返回 400。
- Feed 项直接给出播放 URL 与封面 URL，前端无需拼路径。

**HTTP Range**

- 无 `Range`：200 全量；`Accept-Ranges: bytes`。
- 合法单段：206 + `Content-Range: bytes start-end/size` + 精确 `Content-Length`。
- 越界/多段：416 + `Content-Range: bytes */size`。
- 按 64 KB 分块流式读取，不把整个 MP4 读入内存。
- 成品 URL 带 `Cache-Control: public, max-age=31536000, immutable`。

**播放计数**

- `UPDATE videos SET play_count = play_count + 1 ... RETURNING play_count`，数据库层原子自增，避免并发丢失。

**关键取舍**

- Range 只支持单段：浏览器 `<video>` 的常规行为足够；多段 `multipart/byteranges` 未实现，返回 416。
- Feed 用键集分页而非 OFFSET：数据量大时翻页成本稳定。
- 只有存在 `ready` 成品的视频才进 Feed，避免前端拿到无法播放的卡片。

#### 九、阶段 4：React 前端

**页面结构**

- 单一 React 应用，顶部两个 Tab：刷视频 / 上传视频。
- 开发期 Vite 监听 5173，`/api` 与 `/media` 代理到 FastAPI 8000，前端全部使用相对路径。

**上传台**

1. 选择/拖拽文件后，hash-wasm 在 Web Worker 中按 4 MB 分块流式计算整文件 SHA-256，主线程不阻塞。
2. 调 `/api/uploads/check`，按 `instant / resume / new` 分支处理。
3. 按服务端下发的 `chunk_size` 切片：local 模式 XHR POST 到 FastAPI 分片接口；r2 模式请求预签名 URL，XHR PUT 直传 R2 并读取 ETag。
4. 调 `complete` 合并校验（r2 模式提交 ETag 列表），再用 `useVideoStatus` 每 1.5 秒轮询转码状态。
5. 展示每档 `progress` 与最终文件大小。

**滑动 Feed**

- `scroll-snap-type: y mandatory` + 每个 slide 占满视口，实现上下滑动。
- `IntersectionObserver`（阈值 0.6）判定当前可见视频，只播放当前项。
- 进入可见区时调用播放计数接口；离开时暂停并归零。
- 默认静音自动播放；右上角是全局声音开关，切换视频或底部 Tab 后仍保持。
- 点击画面暂停/播放；底部进度条可点击/拖动跳转，下方显示当前时间与总时长。
- 底部抖音式导航：首页 / 朋友 / + / 消息 / 我；`+` 进入上传台。
- 右侧操作栏：头像、点赞、评论、收藏、分享、音乐碟（目前为 UI 演示，社交数据未接后端）。
- 播放结束统一由 `ended` 兜底重置并重播，避免不同 MP4 封装下 `loop` 行为不一致。

**预加载 / 取消 / LRU**

- 当前项变化时，用 `AbortController` 取消上一轮所有预加载请求。
- 对后 2 条视频各发起 `Range: bytes=0-262143`（256 KB）请求，只取起播字节段。
- 成功结果存入本地 LRU（最多 3 段），统计命中段数与字节数。
- 页面左上角展示“预加载 N 段 / 已取消 N 次 / KB”，方便面试演示。

**播放流畅度（P0）**

- CDN 预连接：`index.html` 静态预连接 CDN；Feed 到齐后再按首个媒体 URL 的 origin 注入 `preconnect` + `dns-prefetch`，同源或已存在时跳过。
- 挂载窗口：只给当前项前后各 2 条挂载 `<video>`，更远的 slide 只显示封面，避免并发请求抢带宽。
- 缓冲门控（当前视频优先）：当前视频缓冲领先 ≥2 秒才允许下一条 `preload="auto"` 并发起 Range 预取；缓冲低于 0.6 秒或出现 `waiting` 立即收回，暂停预取在途请求。
- 滑动意图预取：Feed 容器滚动时临时打开门控 1.5 秒，快速滑动也能提前下载下一条。
- 预热策略：当前项始终 `preload="auto"`；下一条在门控打开后 `auto`，否则 `metadata`；再下一条 `metadata`；只有真正的下一条会显式 `video.load()`（iOS Safari 忽略 preload）。
- 选档策略（`lib/playback.js`）：`saveData` 或 `slow-2g/2g/3g` 选最低档；`deviceMemory ≤ 2GB` 最高 360p；窄屏最高 720p；宽度 ≥1024 且内存 ≥4GB 允许 1080p。码率切换发生在视频与视频之间。
- 预取队列（`usePreload`）：下一条由 `video` 自己的 `preload="auto"` 负责，不重复 Range 预取；更远的 2 条用低优先级 `fetch` 串行预取 256 KB，门控关闭立即 abort。
- UI 减负：播放进度与当前时间用 ref 直接写 DOM，避免 `timeupdate` 高频触发整卡重渲染；操作栏去掉 `backdrop-filter`。
- 埋点：`lib/playbackMetrics.js` 记录每条视频的加载耗时、TTFF、卡顿次数与累计时长（只统计恢复后 ≥100ms 的卡顿），挂到 `window.__feedPlayback`。
- 弱网实测：`scripts/measure_playback.py` 用 Playwright + CDP 限速刷 Feed，输出 JSON/TXT/截图到 `test-results/`。
- 实测（1.5 Mbps / 150 ms，6 条，每条约 2 秒滑动）：TTFF 中位数 11 ms、平均 1.09 s、最大 4.24 s、0 次卡顿；门控前平均 2.74 s、最大 9.09 s、5 次卡顿。偶发高值是带宽不足、预加载来不及，不是播放卡顿。
- 480p 档位暂不启用（2026-12-03 决定），后续需要时再加。

**关键取舍**

- 客户端哈希已改为 hash-wasm + Web Worker 增量计算，内存只与单块大小有关；代价是多一个 Worker/WASM 依赖。
- 预加载的 Range 响应进入浏览器缓存，同时由 LRU 记录字节；若要直接从部分字节起播，需要 MSE/HLS，当前直接用 `<video>` 播完整 MP4。
- 静音自动播放规避浏览器自动播放策略，用户点击后再开声音。

#### 十、生产部署（2026-12-03）

- **访问地址**：`https://feed.astromew.com`（Cloudflare 代理，源站证书 `*.astromew.com`）
- **服务器**：`43.135.144.9`，复用 astro 的 `pgsql`、`redis` 和对外 `nginx`
- **容器**（均加入 `astro_docker_shared-network`，不暴露宿主机端口）：
  - `feed_api`：FastAPI
  - `feed_worker`：Celery + FFmpeg
  - `feed_web`：nginx，托管前端并代理 `/api`、`/media`
- **入口链路**：astro nginx `conf.d/feed.conf` → `feed_web:80` → `feed_api:8000`
- **数据库**：复用 Postgres，独立 `feed` 库与 `feed` 角色；首次从本地 `pg_dump` 导入
- **Redis**：复用实例，使用 8/9 号库，避免与 astro 的 0/1 冲突
- **部署脚本**：服务器 `~/code/astro/astro_docker/deploy_feed.sh`
  1. 拉取 `~/code/feed` 的 master
  2. `docker compose up -d --build`
  3. 等 `feed_api` 健康
  4. `nginx -t` 通过后平滑重载
  5. 通过 `Host: feed.astromew.com` 验证健康和 Feed
- **R2**：生产域名已加入桶 CORS（保留 localhost），上传仍走浏览器预签名直传

#### 十一、关键取舍

- 数据库结构统一由 Alembic 管理，应用启动不再执行 `Base.metadata.create_all`。
- `check` 阶段信任客户端哈希，只在 `complete` 合并时服务端复算校验，避免上传前读整文件。
- 文件系统与数据库无法同一事务提交，采用“先落文件、再写库、失败删文件”的补偿顺序。
- 合并前把会话锁为 `merging`，防止并发重复合并；已完成会话的 `complete` 保持幂等。
