# 一、完整系统架构图

## 1. 总体架构

```mermaid
flowchart LR
  subgraph Browser["浏览器 / React 19"]
    U["上传台<br/>SHA-256 · 分片 · 进度"]
    F["Feed 滑动播放器<br/>scroll-snap · IntersectionObserver"]
    P["预加载器<br/>Range 256KB · LRU 3 · Abort"]
  end

  subgraph API["FastAPI · 8000"]
    AU["上传 API<br/>check / parts / complete / presign"]
    AV["视频 API<br/>详情 · 播放计数"]
    AF["Feed API<br/>键集游标分页"]
    AM["Media API<br/>Range 206 / 416"]
  end

  subgraph Data["状态与内容"]
    PG[("PostgreSQL 18<br/>videos · upload_sessions<br/>upload_parts · video_renditions")]
    RD[("Redis 7<br/>db0 broker · db1 result")]
    FS[("本地存储<br/>local 模式")]
    R2[("Cloudflare R2<br/>生产模式")]
    CDN["Cloudflare CDN<br/>feed-cdn.astromew.com"]
  end

  W["Celery Worker<br/>--pool=solo"]
  FF["FFmpeg / ffprobe"]

  U -->|"check / parts / complete"| AU
  U -->|"presign 后 PUT 分片"| R2
  AU --> PG
  AU --> FS
  AU --> R2
  AU -->|"投递 transcode_video"| RD
  RD --> W
  W --> FF
  FF --> FS
  FF --> R2
  W --> PG

  F -->|"GET /api/feed · POST play"| AF
  F -->|"local 模式 GET MP4"| AM
  F -->|"生产模式 GET MP4"| CDN
  P -->|"GET Range: bytes=0-262143"| AM
  AF --> PG
  AM --> PG
  AM --> FS
  AM -->|"R2 路径 307"| CDN
  CDN --> R2
```

## 2. 数据模型关系

```mermaid
erDiagram
  VIDEOS ||--o{ VIDEO_RENDITIONS : "一个视频多个档位"
  UPLOAD_SESSIONS ||--o{ UPLOAD_PARTS : "一次上传多个分片"
  UPLOAD_SESSIONS }o--o| VIDEOS : "合并成功后关联"

  VIDEOS {
    uuid id PK
    varchar file_hash UK
    text original_path
    bigint original_size
    varchar status
    int duration_ms
    int width
    int height
    text cover_path
    bigint play_count
    timestamptz created_at
  }

  UPLOAD_SESSIONS {
    uuid id PK
    varchar file_hash
    bigint file_size
    int chunk_size
    int total_chunks
    varchar status
    uuid video_id FK
    timestamptz expires_at
  }

  UPLOAD_PARTS {
    bigint id PK
    uuid upload_id FK
    int part_number
    int size
    text storage_path
  }

  VIDEO_RENDITIONS {
    bigint id PK
    uuid video_id FK
    varchar quality
    int width
    int height
    int bitrate_kbps
    text file_path
    varchar status
    smallint progress
    text error
  }
```

关键约束：

- `videos.file_hash` 唯一：秒传依据。
- `upload_parts(upload_id, part_number)` 唯一：重复上传同一片即覆盖，天然幂等。
- `video_renditions(video_id, quality)` 唯一：重试时复用同一行。
- 所有文件路径存相对路径（如 `originals/{id}/original.mp4`），换存储根目录不用改数据。

## 3. 运行时拓扑

| 组件 | 运行位置 | 说明 |
|---|---|---|
| React 开发服务器 | 本机 5173 | Vite 代理 `/api`、`/media` 到 8000 |
| FastAPI | 本机 8000 | 无状态 API，可水平扩展 |
| PostgreSQL 18 | Docker 容器 `pgsql`，5432 | 业务库 `feed`，测试库 `feed_test` |
| Redis 7 | Docker 容器 `redis`，6379 | db0 作 Celery broker，db1 存结果 |
| Celery worker | 本机 | `--pool=solo`，一次只跑一个转码任务 |
| FFmpeg / ffprobe | 本机 | worker 直接调用，避免容器路径映射 |
| 文件存储（local） | 本机 `data/` | 零依赖演示模式，启动时 `FEED_FILE_STORAGE=local` |
| 文件存储（生产） | Cloudflare R2 | `FEED_FILE_STORAGE=r2`，支持 Multipart、预签名直传 |
| CDN | Cloudflare | `feed-cdn.astromew.com`，缓存成品与封面，浏览器直接发 Range |

> 两种存储模式共用同一套 Service 接口；本地模式用于演示，生产模式用于线上。
> R2 模式下分片不经过 FastAPI，由浏览器凭预签名 URL 直传。

## 4. 架构设计原则

1. **元数据与内容分离**：PostgreSQL 存状态与索引，文件系统存字节；数据库事务不会被大文件读写拖长。
2. **重活异步**：上传接口只负责收片与合并，转码交给 Celery，上传响应不被 FFmpeg 阻塞。
3. **内容不可变**：原始文件与转码成品写入后不再修改；重试写临时文件再原子改名。
4. **幂等优先**：分片 upsert、`complete` 重复调用、秒传，都保证重复请求不会产生脏数据。
5. **为播放省流**：MP4 + faststart + HTTP Range，首帧只需少量字节；当前只生成 360p，档位结构预留扩展。
6. **可替换边界**：`Storage` 封装本地目录，后续可换对象存储；Celery/Redis 也可换托管服务。

## 5. 一次请求的角色分工

- **上传台**：计算哈希、切片、逐片上传、轮询转码状态。
- **上传 API**：判定秒传/续传、校验分片、合并、写元数据、投递任务。
- **Celery worker**：探测元数据、选择档位、调用 FFmpeg、回写进度与成品信息。
- **Feed API**：只查询可播放视频，用游标返回下一页。
- **Media API**：解析 Range、返回 206/416，按块读文件。
- **浏览器播放器**：只播当前项，预加载后两条的起播字节段。

更细的模块职责见 [02-modules.md](02-modules.md)，端到端时序见 [03-data-flow.md](03-data-flow.md)。
