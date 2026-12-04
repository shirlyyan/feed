# 四、各核心模块的设计方案及关键实现代码

## 1. 秒传 / 续传 / 新会话：一个 check 接口三种结果

文件：`src/backend/app/services/upload_service.py:86`

```python
# 1) 秒传：videos 里已有完整视频
existing = self.db.scalar(select(Video).where(Video.file_hash == file_hash))
if existing is not None:
    return {"mode": "instant", "video_id": existing.id}

# 2) 续传：同 hash + 同大小 + active 会话
session = self.db.scalar(
    select(UploadSession)
    .where(
        UploadSession.file_hash == file_hash,
        UploadSession.file_size == file_size,
        UploadSession.status == "active",
    )
    .order_by(UploadSession.created_at.desc())
    .limit(1)
)
if session is not None and self._is_expired(session, now):
    session.status = "expired"
    self.db.commit()
    session = None

if session is not None:
    return {
        "mode": "resume",
        "upload_id": session.id,
        "chunk_size": session.chunk_size,
        "total_chunks": session.total_chunks,
        "uploaded_parts": self._uploaded_parts(session.id),
    }

# 3) 新会话：total_chunks 向上取整
total_chunks = math.ceil(file_size / self.chunk_size)
session = UploadSession(..., status="active", expires_at=...)
```

设计考虑：

- 秒传只认 `videos`，不认“有过上传会话”，避免半截文件被误判。
- 续传以 `upload_parts` 的实际行数为准，客户端不需要自己记录进度。
- 返回 `chunk_size` 由服务端决定，客户端按同一规则切片，避免双方不一致。
- 过期会话先置 `expired` 再新建，保留历史但不干扰续传。

## 2. 分片上传：精确大小 + 幂等覆盖

文件：`src/backend/app/services/upload_service.py:168`

```python
expected_size = min(
    session.chunk_size,
    session.file_size - session.chunk_size * (part_number - 1),
)
if len(data) != expected_size:
    raise PartSizeMismatch(expected_size, len(data))

path = self.storage.save_part(upload_id, part_number, data)

part = self.db.scalar(
    select(UploadPart).where(
        UploadPart.upload_id == upload_id,
        UploadPart.part_number == part_number,
    )
)
if part is None:
    part = UploadPart(...)
    self.db.add(part)
else:
    part.size = len(data)          # 重复上传同一片：覆盖，保持幂等
    part.storage_path = ...
```

文件落盘同样是“先写临时文件再原子改名”：

```python
# services/storage.py:33
path = self.part_path(upload_id, part_number)
path.parent.mkdir(parents=True, exist_ok=True)
tmp = path.with_suffix(".tmp")
tmp.write_bytes(data)
tmp.replace(path)
```

设计考虑：

- 精确校验每片字节数，能尽早发现客户端切片错误。
- `(upload_id, part_number)` 唯一约束 + upsert，使重传天然幂等。
- 原子改名避免进程崩溃留下半截分片被当作完整分片。
- 表结构不在会话上存“已传片数”，避免派生字段双写不一致。

## 3. 合并：行锁 + 流式哈希 + 原子落盘

文件：`src/backend/app/services/upload_service.py:244`

```python
session = self.db.scalar(
    select(UploadSession)
    .where(UploadSession.id == upload_id)
    .with_for_update()             # 防止两个 complete 并发
)
...
missing = sorted(set(range(1, session.total_chunks + 1)) - uploaded)
if missing:
    raise IncompleteUpload(missing)

session.status = "merging"
self.db.commit()

actual_hash = self.storage.merge_parts(upload_id, session.total_chunks)
if actual_hash != session.file_hash:
    session.status = "failed"
    self.db.commit()
    self.storage.cleanup_upload(upload_id)
    raise HashMismatch

final_path = self.storage.promote_original(upload_id, video_id)
video = Video(..., original_path=self.storage.relative_path(final_path))
self.db.add(video)
self.db.flush()
session.status = "completed"
session.video_id = video_id
self.db.commit()
```

合并本身是流式的，不会把整个视频读进内存：

```python
# services/storage.py:45
tmp = self.merged_tmp_path(upload_id)
digest = hashlib.sha256()
with tmp.open("wb") as out:
    for part_number in range(1, total_chunks + 1):
        with self.part_path(upload_id, part_number).open("rb") as src:
            while chunk := src.read(_COPY_BUFFER):
                digest.update(chunk)
                out.write(chunk)
return digest.hexdigest()
```

设计考虑：

- `FOR UPDATE` + `active → merging` 状态门禁，避免重复合并。
- 边合并边算 SHA-256，只读一遍文件。
- 文件系统与数据库无法同一事务：顺序是“先落文件、再写库、失败删文件”。
- 已完成会话再次 `complete` 直接返回既有视频，接口幂等。

## 4. 异步转码：档位决策、faststart、进度回写

文件：`src/backend/app/services/transcode_service.py`

### 档位决策

当前只配置 360p：

```python
# services/transcode_service.py:27
# 用户决定：上传视频只转 360p，其余档位暂不生成
LADDER = (
    ("360p", 360, 800),
)

# services/transcode_service.py:367
short_side = min(info.width, info.height)
targets = tuple(item for item in LADDER if item[1] <= short_side)
if targets:
    return targets
# 源视频比最低档还小：保留原短边，避免上采样
return ((f"{short_side}p", short_side, 600),)
```

代码结构本身支持多档位：在 `LADDER` 中增加 `("720p", 720, 2000)`、`("1080p", 1080, 4000)` 即可，按短边过滤、不上采样。当前只生成 360p 是为了把作业重点放在上传、转码、分发和播放流畅度上。

横屏按高度缩放，竖屏按宽度缩放：

```python
if info.width >= info.height:
    vf = f"scale=-2:{target}:flags=lanczos"
else:
    vf = f"scale={target}:-2:flags=lanczos"
```

### FFmpeg 关键参数

```python
cmd = [
    self.ffmpeg_bin, "-hide_banner", "-y",
    "-i", str(source),
    "-map", "0:v:0", "-map", "0:a:0?",
    "-vf", vf,
    "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main",
    "-pix_fmt", "yuv420p",
    "-b:v", f"{bitrate_kbps}k",
    "-maxrate", f"{int(bitrate_kbps * 1.2)}k",
    "-bufsize", f"{bitrate_kbps * 2}k",
    "-c:a", "aac", "-b:a", "96k", "-ac", "2",
    "-movflags", "+faststart",
    "-progress", "pipe:1", "-nostats",
    str(tmp),
]
```

### 进度解析

```python
for raw in process.stdout:
    line = raw.strip()
    if line.startswith(("out_time_us=", "out_time_ms=")):
        elapsed_us = _parse_int(line.split("=", 1)[1])
        percent = min(99, (elapsed_us // 1000) * 100 // info.duration_ms)
        if percent - last_saved >= 5:   # 每 5% 落库一次
            rendition.progress = percent
            self.db.commit()
            last_saved = percent
```

设计考虑：

- `-movflags +faststart` 把 `moov` 移到文件头，播放器无需下完整个文件即可起播。
- `-map 0:v:0` / `-map 0:a:0?` 只取首路视频和可选音频，避免字幕/数据流干扰。
- 单档失败只标记该档，其他档继续；全部失败才把视频置 `failed`。
- 先写 `*.tmp.mp4`，成功再 `replace`，分发端不会读到半成品。

> R2 模式：`TranscodeService.run` 检测到 `r2://` 原片时，先从 R2 下载到临时目录，转码完成后把成品和封面上传 R2，数据库存 `r2://bucket/key`；本地路径逻辑保持不变。

## 5. HTTP Range：206 / 416 与按块读取

文件：`src/backend/app/services/range.py:15`

```python
if not header.startswith("bytes="):
    raise RangeNotSatisfiable
spec = header[len("bytes="):].strip()
if "," in spec:                     # 多段暂不支持
    raise RangeNotSatisfiable

start_text, sep, end_text = spec.partition("-")
if start_text == "":
    suffix = int(end_text)          # bytes=-500
    return max(0, size - suffix), size - 1

start = int(start_text)
end = int(end_text) if end_text else size - 1
if start < 0 or start >= size or end < start:
    raise RangeNotSatisfiable
return start, min(end, size - 1)
```

响应构造：

```python
# api/media.py:43
try:
    start, end = parse_range_header(range_header, size)
except RangeNotSatisfiable:
    return Response(
        status_code=416,
        headers={**headers, "Content-Range": f"bytes */{size}"},
    )

length = end - start + 1
headers["Content-Range"] = f"bytes {start}-{end}/{size}"
headers["Content-Length"] = str(length)
return StreamingResponse(
    _iter_file(path, start, length),
    status_code=206,
    media_type="video/mp4",
    headers=headers,
)
```

`_iter_file` 每次读 64 KB：

```python
with path.open("rb") as fh:
    fh.seek(start)
    remaining = length
    while remaining > 0:
        chunk = fh.read(min(_CHUNK_SIZE, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        yield chunk
```

设计考虑：

- 只支持单段 Range：浏览器 `<video>` 的常规行为足够，多段返回 416。
- 流式读取，内存占用与视频大小无关。
- 206 返回精确 `Content-Length`，浏览器可计算进度与剩余字节。
- 成品 URL 带 `Cache-Control: immutable`，内容不变可长期缓存。

## 6. Feed 键集游标分页

文件：`src/backend/app/api/feed.py:29`

```python
ready_rendition = exists().where(
    VideoRendition.video_id == Video.id,
    VideoRendition.status == "ready",
)
stmt = (
    select(Video)
    .where(Video.status == "ready", ready_rendition)
    .order_by(Video.created_at.desc(), Video.id.desc())
    .limit(limit + 1)               # 多取一条判断 has_more
)

if cursor:
    last_created_at, last_id = decode_cursor(cursor)
    stmt = stmt.where(
        or_(
            Video.created_at < last_created_at,
            and_(
                Video.created_at == last_created_at,
                Video.id < last_id,
            ),
        )
    )
```

游标编解码（`services/feed_cursor.py:17`）：

```python
payload = json.dumps(
    {"t": created_at.isoformat(), "id": str(video_id)},
    separators=(",", ":"),
).encode()
return base64.urlsafe_b64encode(payload).decode().rstrip("=")
```

设计考虑：

- 键集分页不随页码加深而变慢，适合无限下滑。
- `(created_at, id)` 复合排序键处理同一秒创建的视频，避免翻页重复/遗漏。
- Feed 只返回 `ready` 且存在 `ready` 档位的视频。
- 播放计数用数据库原子自增：

```python
# api/videos.py
update(Video)
.where(Video.id == video_id)
.values(play_count=Video.play_count + 1)
.returning(Video.play_count)
```

## 7. 前端分片上传：流式哈希 + XHR 进度

文件：`src/frontend/src/lib/hash.worker.js` + `src/frontend/src/lib/hashClient.js`

主线程把 `File` 交给 Worker，Worker 用 `hash-wasm` 增量计算，不把整文件读进内存：

```js
// hash.worker.js
const hasher = await createSHA256();
hasher.init();

let offset = 0;
while (offset < file.size) {
  const end = Math.min(offset + chunkSize, file.size);
  const buffer = await file.slice(offset, end).arrayBuffer();
  hasher.update(new Uint8Array(buffer));
  offset = end;
  self.postMessage({ type: "progress", loaded: offset, total: file.size });
}

self.postMessage({ type: "done", hash: hasher.digest("hex") });
```

`hashClient.js` 负责创建 Worker、转发进度，并在 `AbortController` 触发时终止 Worker。

单分片上传（`lib/uploader.js:5`）：

```js
xhr.open("POST", `/api/uploads/${uploadId}/parts/${partNumber}`);
xhr.upload.onprogress = (event) => {
  if (event.lengthComputable) onLoaded(event.loaded);
};
const form = new FormData();
form.append("file", blob, `part-${partNumber}`);
xhr.send(form);
```

> R2 模式不使用上面的本地 POST：`uploadPartToUrl` 先调 `/presign` 拿预签名 URL，
> 再直接 `PUT` 到 R2，并从响应头读取 `ETag` 用于 Multipart Complete。

设计考虑：

- `check` 返回的 `chunk_size` 与 `total_chunks` 直接驱动切片循环。
- 已上传片号跳过，实现断点续传。
- XHR 的上传进度事件比 fetch 更完整；`AbortController` 可取消未完成分片。
- 流式哈希的内存只与 4 MB 分块大小有关；Worker 避免主线程卡顿；取消上传时终止 Worker。
- 客户端 hash 只用于秒传/续传判断，服务端在合并时仍会复算 SHA-256。

## 8. 前端预加载、取消与 LRU

Range 预加载（`lib/preload.js:7`）：

```js
const response = await fetch(url, {
  headers: { Range: `bytes=0-${PRELOAD_BYTES - 1}` },
  signal,
});
const blob = await response.blob();
```

只预取后第 2、3 条，跳过下一条（`hooks/usePreload.js:7-54`）：

```js
const LOOKAHEAD = 2;
const SKIP_NEXT = 1;

const controller = new AbortController();
const targets = items.slice(
  activeIndex + 1 + SKIP_NEXT,
  activeIndex + 1 + SKIP_NEXT + LOOKAHEAD
);

const run = async () => {
  for (const item of targets) {
    if (controller.signal.aborted) return;
    const url = pickPlaybackUrl(item);
    if (!url || cacheRef.current.has(url)) continue;

    const result = await prefetchInitialRange(url, controller.signal);
    if (controller.signal.aborted) return;
    cacheRef.current.set(url, result);
  }
};
run();

return () => controller.abort();
```

- 下一条由 `<video preload="auto">` 自己负责，`usePreload` 不重复下载。
- 预取串行、低优先级，滑动时用一个 `AbortController` 取消整轮。

LRU 淘汰最久未用的段（`lib/lru.js:5`）：

```js
set(key, value) {
  if (this.map.has(key)) this.map.delete(key);
  this.map.set(key, value);
  while (this.map.size > this.maxEntries) {
    const oldest = this.map.keys().next().value;
    this.map.delete(oldest);
  }
}
```

设计考虑：

- 只取 256 KB 起播段，预加载流量可控。
- 只有 `activeIndex` 变化或组件卸载时才 abort 本轮在途请求；缓冲门控关闭只暂停开始下一段，不中断已发出的请求。
- 计数区分 `completed` / `aborted` / `skipped` / `failed`，`aborted` 只统计真实被中断的请求，不统计 effect 重建次数。
- LRU 最多 3 段，内存有上限；页面左上角暴露缓存/完成/中断/跳过统计，字段含义见 [05-performance.md](05-performance.md) 的“左上角诊断栏”。
- 当前直接用 `<video>` 播完整 MP4；预加载段主要起“热身浏览器缓存 + LRU 记账”作用，真正的部分字节起播需要 MSE/HLS，见文档 05。
