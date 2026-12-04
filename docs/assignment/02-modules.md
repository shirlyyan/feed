# 二、各模块职责及技术选型说明

## 1. 技术选型总表

| 技术 | 角色 | 选型理由 | 备选与放弃原因 |
|---|---|---|---|
| React 19 + Vite 6 | 前端单页应用 | 两个 Tab 一个应用即可；Vite 启动快、配置少，开发期可代理 API | Next.js：本项目无 SSR/SEO 需求，增加复杂度 |
| FastAPI | HTTP API | Pydantic 校验、自动 OpenAPI、原生 async、与 FFmpeg 子进程配合简单 | Flask：类型校验与文档需额外拼装 |
| SQLAlchemy 2 | ORM 与事务 | 2.0 类型化写法、行锁与 `RETURNING` 表达清晰 | 原生 SQL：可读性与复用性较差 |
| PostgreSQL 18 | 元数据与状态 | 事务、唯一约束、`UPDATE ... RETURNING`、游标分页索引成熟 | SQLite：并发写与行级锁能力不足 |
| Redis 7 | Celery broker / result | 低延迟、部署简单；broker 与结果分库隔离 | RabbitMQ：本项目单机演示无需额外运维复杂度 |
| Celery 5 | 异步任务 | 任务投递、worker 分离、失败可见；后续可加重试与定时清理 | FastAPI BackgroundTasks：进程内执行，重启即丢任务 |
| FFmpeg / ffprobe | 转码与元数据 | 事实标准；`-movflags +faststart` 一行解决 moov 前置 | 云转码：面试作业要求本地可演示 |
| 本地文件系统 / Cloudflare R2 | 本地目录或 S3 兼容对象存储 | 本地零依赖、便于观察；R2 免出网费，支持 Multipart、预签名 URL 和 Range | 纯 AWS S3：可实现，但 R2 对视频出网更划算 |
| Cloudflare CDN | 成品与封面分发 | 边缘缓存 + 长缓存头，浏览器直接发 Range | 自建 nginx：需要自己处理缓存、回源和证书 |

## 2. 后端模块

```text
src/backend/app/
├── main.py              FastAPI 入口、CORS（建表由 Alembic 管理）
├── config.py            FEED_* 环境配置
├── db.py                Engine / Session / Declarative Base
├── deps.py              Storage 依赖注入
├── celery_app.py        Celery 实例（Redis broker / backend）
├── api/
│   ├── uploads.py       上传接口与领域异常 → HTTP 映射
│   ├── videos.py        视频详情、播放计数
│   ├── feed.py          Feed 键集游标分页
│   └── media.py         MP4（当前 360p）/ 封面分发与 Range
├── models/              videos / upload_sessions / upload_parts / video_renditions
├── schemas/             请求响应 Pydantic 模型
├── services/
│   ├── storage.py       本地目录存储抽象
│   ├── upload_service.py 秒传、续传、分片校验、合并、哈希校验
│   ├── transcode_service.py ffprobe、档位选择、FFmpeg、进度、封面
│   ├── range.py         Range 头解析（单段）
│   └── feed_cursor.py   游标编解码
└── tasks/transcode.py   Celery 转码任务入口
```

### 职责边界

| 模块 | 负责 | 不负责 |
|---|---|---|
| `api/uploads.py` | 参数解析、调用 Service、异常映射 | 不拼装 ffmpeg 命令、不直接写文件 |
| `api/media.py` | 校验档位、读文件、Range 响应 | 不生成视频、不改元数据 |
| `api/feed.py` | 查询可播放视频、构造播放 URL | 不做推荐排序 |
| `services/upload_service.py` | 上传状态机与文件落盘编排 | 不做转码 |
| `services/transcode_service.py` | 档位决策、FFmpeg 调用、进度回写 | 不处理 HTTP |
| `services/storage.py` | 路径约定、原子写、顺序合并 | 不关心视频业务状态 |
| `tasks/transcode.py` | 自建 DB 会话、调用转码服务 | 不共享 Web 请求的 Session |

## 3. 前端模块

```text
src/frontend/src/
├── App.jsx                 Feed/上传页与底部导航切换
├── api.js                  fetch 封装与错误提取
├── components/
│   ├── UploadTab.jsx       选择/拖拽、哈希、分片、进度、转码轮询
│   ├── FeedTab.jsx         全屏滑动容器、可见项判定、无限加载
│   └── VideoSlide.jsx      播放/暂停、进度与时间、右侧操作栏
├── hooks/
│   ├── useFeed.js          游标分页与去重追加
│   ├── usePreload.js       后 2 条预加载、LRU、Abort 取消
│   └── useVideoStatus.js   转码状态轮询（1.5s，最多 40 次）
└── lib/
    ├── hash.js             兼容导出
    ├── hashClient.js       Worker 封装与取消
    ├── hash.worker.js      hash-wasm 流式 SHA-256
    ├── uploader.js         XHR 分片上传与进度
    ├── lru.js              最多 3 段的 LRU
    ├── preload.js          Range: bytes=0-262143
    └── playback.js         按网络/内存/屏幕封顶选档
```

### 前端职责划分

- **上传台**：只关心“如何把一个文件可靠地传上去”，不关心转码实现。
- **FeedTab**：只负责容器滚动、当前项判定与分页触发。
- **VideoSlide**：只负责单条视频的播放/暂停/静音与播放计数。
- **usePreload**：只负责“提前取下一段字节”和取消，不直接控制播放器。
- **lib/**：纯函数/纯类，方便单独阅读和测试。

> 当前后端 `LADDER` 只配置 360p；`playback.js` 的封顶逻辑为后续 720p/1080p 预留，不需要改前端。

## 4. 数据模型职责

| 表 | 存什么 | 生命周期 |
|---|---|---|
| `videos` | 视频主记录、原始文件路径、转码总状态、播放数 | 合并成功后创建 |
| `upload_sessions` | 一次上传的文件身份、切片规则、状态、过期时间 | check 时创建，合并后完成 |
| `upload_parts` | 已收到的每个分片及其大小、路径 | 上传分片时 upsert，合并后清理 |
| `video_renditions` | 每个清晰度档位的规格、文件、进度、错误 | 转码时创建/重置 |

设计原则：**不存可推导的冗余字段**。例如“已上传片数”不单独存，统一从 `upload_parts` 聚合，避免双写不一致。

## 5. 关键选型取舍

### 5.1 为什么用 MP4 + faststart，而不是 HLS

- 本实现选择“MP4 + HTTP Range + 端侧预加载”，MP4 渐进式下载能直接演示 206 与字节段预加载。
- 当前转码只生成 360p；前端选档逻辑按网络、内存、屏幕封顶，随时可以在 `LADDER` 中增加 720p/1080p。
- HLS 需要切片、m3u8、MSE 或 hls.js，链路更长；短视频场景下 MP4 更简单、首帧更可控。
- 代价是缺少流内自适应码率；文档 05 中给出 HLS/CMAF 的演进方案。

### 5.2 为什么 Redis 只做 broker，不存业务状态

- 业务状态以 PostgreSQL 为准，Redis 丢失不会导致上传/转码记录丢失。
- broker 与结果后端用 0/1 号库隔离，避免与未来缓存 Key 混用。

### 5.3 为什么转码任务由 worker 自建数据库会话

- Celery 任务运行在独立进程，不能复用 Web 请求的 Session。
- 每个任务一个短生命周期 Session，任务结束即关闭，避免连接泄漏。

### 5.4 为什么存储层单独抽象

- 上传、转码、分发都只依赖 `Storage` 的方法，不直接拼路径。
- 后续换 S3/OSS 时，只需替换 `Storage` 实现，业务服务不动。
