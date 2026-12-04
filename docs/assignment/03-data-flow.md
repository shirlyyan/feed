# 三、从上传到播放的完整数据流转

## 1. 上传、秒传与合并

```mermaid
sequenceDiagram
  autonumber
  participant C as 浏览器
  participant A as FastAPI
  participant DB as PostgreSQL
  participant FS as 本地存储
  participant R as Redis

  C->>C: 读取文件并计算 SHA-256
  C->>A: POST /api/uploads/check<br/>{file_hash, file_name, file_size}
  A->>DB: SELECT videos WHERE file_hash = ?
  alt 已有同哈希视频
    A-->>C: {mode: "instant", video_id}
  else 有同 hash + 同大小的 active 会话
    A->>DB: 查询会话与已上传片号
    A-->>C: {mode: "resume", upload_id, uploaded_parts}
  else 没有记录
    A->>DB: INSERT upload_sessions(status=active)
    A-->>C: {mode: "new", upload_id, chunk_size, total_chunks}
  end

  loop 每个缺失分片
    C->>A: POST /api/uploads/{id}/parts/{n}（multipart）
    A->>A: 校验片号与精确字节数
    A->>FS: 写 .tmp 后原子改名为 {n}.part
    A->>DB: UPSERT upload_parts(upload_id, part_number)
    A-->>C: 201
  end

  C->>A: POST /api/uploads/{id}/complete
  A->>DB: SELECT ... FOR UPDATE，status=merging
  A->>DB: 校验片号齐全、分片总大小
  A->>FS: 按片号顺序合并，同时计算 SHA-256
  alt 摘要与客户端声明不一致
    A->>DB: status=failed
    A->>FS: 删除临时文件
    A-->>C: 400 file hash mismatch
  else 校验通过
    A->>FS: merged.tmp 原子移动为 originals/{video_id}/original.mp4
    A->>DB: INSERT videos(status=uploaded)
    A->>DB: upload_sessions.status=completed
    A->>FS: 删除分片目录
    A->>R: 投递 transcode_video(video_id)
    A-->>C: {video_id, status: "uploaded"}
  end
```

> R2 模式差异：分片不经过 FastAPI。前端先调用
> `POST /api/uploads/{id}/parts/{n}/presign` 拿预签名 URL，浏览器直接 `PUT` 到 R2；
> `complete` 提交 `{parts:[{part_number, etag}]}`，后端与 R2 `ListParts` 合并后完成 Multipart，再流式读取对象复算 SHA-256。
> R2 模式下，配置 CDN 公共域名后 Feed 返回稳定的 CDN 播放/封面 URL（`feed-cdn.astromew.com`），浏览器直接发 Range 请求并由 Cloudflare 缓存；未配置公共域名时回退预签名 URL。`/media` 路由遇到 R2 路径会 307 重定向。

要点：

- **秒传优先于续传**：只有 `videos` 里已有完整记录才秒传，避免把半截会话误判为完成。
- **分片大小严格校验**：除最后一片外必须恰好等于 `chunk_size`，防止客户端切片错误。
- **合并时复算哈希**：`check` 阶段信任客户端哈希以省一次全文件读取，最终仍由服务端验证。
- **投递失败不回滚上传**：视频停留在 `uploaded`，可以后续补投任务。

## 2. 异步转码

```mermaid
sequenceDiagram
  autonumber
  participant R as Redis
  participant W as Celery Worker
  participant F as FFmpeg / ffprobe
  participant DB as PostgreSQL
  participant FS as 本地存储

  R->>W: transcode_video(video_id)
  W->>DB: 读取 videos 记录
  W->>F: ffprobe original.mp4
  F-->>W: duration / width / height
  W->>DB: status=transcoding，回填元数据

  loop 当前档位（仅 360p；LADDER 可扩展 720p/1080p）
    W->>DB: rendition.status=processing, progress=0
    W->>F: ffmpeg -vf scale -c:v libx264<br/>-movflags +faststart
    F-->>W: -progress 输出 out_time_us
    W->>DB: 每前进 5% 写一次 progress
    W->>FS: 成功后将 *.tmp.mp4 原子改名为 {quality}.mp4
    W->>DB: rendition.status=ready，写宽高/大小/完成时间
  end

  W->>FS: 从最高档成品抽封面 covers/{id}.jpg
  W->>DB: 至少一档成功 → videos.status=ready<br/>全部失败 → failed
```

要点：

- **当前只生成 360p**：`LADDER` 只配置了 360p，先把链路和播放流畅度跑通；扩展 720p/1080p 时保持“按源短边过滤、不上采样”的规则。
- **单档失败不阻断**：某一档失败只标记该 `video_renditions` 行，其他档继续。
- **进度落库节流**：每 5% 一次，避免频繁事务。
- **临时文件**：先写 `*.tmp.mp4`，成功再改名，分发端不会读到半成品。

## 3. Feed 与播放

```mermaid
sequenceDiagram
  autonumber
  participant C as 浏览器
  participant A as FastAPI
  participant DB as PostgreSQL
  participant FS as 本地存储

  C->>A: GET /api/feed?limit=5&cursor=...
  A->>DB: ready 视频 + 存在 ready 成品的 EXISTS 子查询<br/>ORDER BY created_at DESC, id DESC
  A-->>C: {items, next_cursor}

  Note over C: 当前 slide 进入可见区
  C->>A: GET /media/videos/{id}/360p.mp4<br/>Range: bytes=0-262143
  A->>DB: 校验 rendition.status=ready
  A->>FS: seek 0，读 256 KB
  A-->>C: 206 Content-Range: bytes 0-262143/size

  Note over C: 同时预加载后 2 条
  C->>A: GET /media/videos/{next}/360p.mp4<br/>Range: bytes=0-262143（可被 Abort）
  A-->>C: 206

  C->>A: POST /api/videos/{id}/play
  A->>DB: UPDATE videos SET play_count = play_count + 1 RETURNING
  A-->>C: {play_count}
```

播放端细节：

- `<video>` 自身按需发起 Range 请求，服务端返回 206；用户拖动进度条也是同一机制。
- 预加载只取前 256 KB 起播段，存入本地 LRU（最多 3 段）。
- 连续快速滑动时，`AbortController` 取消上一轮未完成的 Range 请求。
- Feed 只返回 `ready` 且至少有一个 `ready` 档位的视频，避免“有卡片但播不了”。

## 4. 状态机

### 上传会话

```mermaid
stateDiagram-v2
  [*] --> active: check 新建
  active --> merging: complete
  merging --> completed: 哈希校验通过
  merging --> failed: 合并异常 / 哈希不符
  active --> aborted: 客户端放弃
  active --> expired: 超过 TTL
  completed --> [*]
  failed --> [*]
  aborted --> [*]
  expired --> [*]
```

### 视频

```mermaid
stateDiagram-v2
  [*] --> uploaded: 合并成功
  uploaded --> transcoding: worker 开始
  transcoding --> ready: 至少一档成功
  transcoding --> failed: 全部档位失败
  uploaded --> failed: 原文件缺失 / 探测失败
```

### 单个档位

```mermaid
stateDiagram-v2
  [*] --> processing: 任务开始
  processing --> ready: FFmpeg 成功
  processing --> failed: FFmpeg 失败
```

## 5. 异常与补偿

| 场景 | 处理 |
|---|---|
| 客户端分片大小不对 | 400，分片不落库，可重传 |
| 重复上传同一分片 | UPSERT 覆盖，保持幂等 |
| 合并时哈希不符 | 会话置 `failed`，删除临时文件，不产生视频 |
| `complete` 重复调用 | 已完成会话直接返回既有 `video_id` |
| Redis 不可用 | 上传成功，仅投递失败；视频停留在 `uploaded` |
| 单档转码失败 | 该档置 `failed` 并记录错误，其他档继续 |
| 所有档位失败 | 视频置 `failed`，不进入 Feed |
| 上传会话过期 | check 时标记 `expired`，重新创建会话 |
