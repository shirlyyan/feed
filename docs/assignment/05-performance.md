# 五、性能优化方案及技术取舍说明

## 1. 性能目标

| 目标 | 关键手段 |
|---|---|
| 上传不因大文件阻塞 API | 分片上传 + 异步转码 |
| 重复文件不浪费带宽 | 文件级 SHA-256 秒传 |
| 起播快 | faststart + 多档位 + HTTP Range |
| 滑动流畅 | 只播放当前项 + scroll-snap + CSS 合成层 |
| 预加载不浪费流量 | 只取 256 KB 起播段 + 滑动取消 + LRU 限容 |
| 服务端内存可控 | 合并/分发/转码全部流式处理 |
| Feed 翻页稳定 | 键集游标分页，避免深 OFFSET |
| 并发计数不丢 | 数据库原子自增 |

## 2. 上传侧

### 2.1 秒传省掉整文件传输

`check` 先查 `videos.file_hash`，命中直接返回已有 `video_id`。对于重复文件，网络传输从“整个文件”降为“一次哈希 + 一个小请求”。

代价：客户端要先读完整个文件计算 SHA-256。当前用 `hash-wasm` 在 Web Worker 中按 4 MB 分块增量计算，内存峰值只与单块大小有关；主线程继续响应 UI，哈希进度也能实时展示。

### 2.2 断点续传省掉重复分片

`check` 返回已上传片号，客户端只补缺失分片；单片重复上传按 upsert 覆盖。网络抖动或用户取消后，不需要从头再来。

### 2.3 服务端流式合并

合并按 1 MB 块顺序读写，边写边算 SHA-256：

```python
while chunk := src.read(_COPY_BUFFER):
    digest.update(chunk)
    out.write(chunk)
```

内存占用与视频大小无关。代价是串行 I/O；生产可考虑对象存储的多段合并（S3 Multipart Upload Complete），由存储服务内部完成。

### 2.4 分片大小取舍

默认 5 MB：

- 太小：请求数多，HTTP 开销与数据库写入次数上升。
- 太大：失败重传成本高，上传进度粒度粗。
- 5 MB 在本地演示与一般网络下是折中值，可通过 `FEED_UPLOAD_CHUNK_SIZE` 调整。

## 3. 转码侧

### 3.1 只生成不高于源的档位

```python
short_side = min(info.width, info.height)
targets = tuple(item for item in LADDER if item[1] <= short_side)
```

720p 源不会生成 1080p，避免无意义的上采样：节省 CPU、存储与带宽，画质也不会更好。

### 3.2 编码参数

- `libx264 -preset veryfast`：编码速度优先，适合本地演示与交互式上传。
- `-profile:v main`：兼容性广，移动端浏览器可播。
- `-pix_fmt yuv420p`：避免部分浏览器无法解码。
- `-maxrate / -bufsize`：限制峰值码率，减少网络抖动导致的卡顿。
- 单 worker `--pool=solo`：避免多个 FFmpeg 同时抢满 CPU。

代价：`veryfast` 在同等码率下画质略低于 `slow`；生产可在离线批处理中使用更慢的 preset。

### 3.3 faststart

`-movflags +faststart` 把 `moov` 从文件尾移到文件头。播放器拿到文件头即可解析索引并开始请求媒体数据，不必等整个文件下载完。代价是转码结束后多一次文件重写（moov 搬移），换来显著更短的起播时间。

### 3.4 进度回写节流

解析 FFmpeg `-progress` 的 `out_time_us`，每前进 5% 才写一次数据库。避免每帧/每秒写库造成事务压力，同时前端仍能看到平滑进度。

## 4. 分发与播放

### 4.1 HTTP Range + 流式响应

- 浏览器 `<video>` 天然按需发起 Range 请求；服务端返回 206 与精确 `Content-Range`。
- 服务端按 64 KB 块读文件并流式发送，内存占用与视频大小无关。
- 无 Range 时返回 200 全量，兼容普通下载。
- 越界返回 416，并带 `Content-Range: bytes */size`，客户端可纠正。

### 4.2 缓存头

成品 URL 使用：

```text
Cache-Control: public, max-age=31536000, immutable
```

视频内容按 `video_id + quality` 固定，不会原地修改，适合长期缓存。代价是如果未来支持“替换视频内容”，必须换 URL 或加版本号。

### 4.3 默认 720p

前端优先选择 720p 档位：

```js
const preferred =
  item.renditions.find((r) => r.quality === "720p") ?? item.renditions[0];
```

在本地/移动网络下，720p 的起播速度和清晰度平衡最好；1080p 留给大屏或手动切换（后续可加档位选择器）。

### 4.4 预加载 256 KB + 取消 + LRU

- 只预取后 2 条视频的前 256 KB，覆盖大多数 MP4 的起播所需头部数据。
- 当前项变化时，effect 清理函数 abort 上一轮所有未完成请求，避免连续滑动产生无效流量。
- LRU 最多 3 段，内存有上限；命中时先删再插，保持最近使用顺序。
- 页面左下角展示缓存段数、取消次数、缓存字节数，便于面试现场演示。

代价：当前 `<video>` 仍直接播放完整 URL，预加载段主要起“热身浏览器缓存 + LRU 记账”作用；真正的“部分字节直接起播”需要 MSE/HLS。

### 4.5 只播放当前项

`IntersectionObserver`（阈值 0.6）判定当前可见 slide；离开的 slide 暂停并归零。避免多个 `<video>` 同时解码，降低 CPU/GPU 与内存占用。

配合 `scroll-snap-type: y mandatory` 与 `scroll-snap-stop: always`，滑动定位稳定，减少“半屏卡住”的状态。

## 5. 数据与接口

### 5.1 键集游标分页

```sql
WHERE (created_at < :t)
   OR (created_at = :t AND id < :last_id)
ORDER BY created_at DESC, id DESC
LIMIT :limit + 1
```

- 不随页码加深而变慢；适合无限下滑。
- `limit + 1` 判断 `has_more`，避免额外 COUNT 查询。
- 只查 `status = ready` 且存在 `ready` 档位的视频，减少无效卡片。

### 5.2 播放计数原子自增

```sql
UPDATE videos
SET play_count = play_count + 1
WHERE id = :id
RETURNING play_count;
```

数据库层原子操作，避免“先读后写”的并发丢更新。

## 6. 技术取舍一览

| 选择 | 收益 | 代价 / 放弃的方案 |
|---|---|---|
| MP4 + faststart | 实现简单，直接演示 Range 与字节段预加载 | 无自适应码率；HLS/DASH 更灵活但链路长 |
| 文件级秒传 | 重复文件零传输 | 客户端先完整读一遍文件；已改为 Worker + hash-wasm 流式哈希 |
| 分片上传 + 服务端合并 | 可续传、可并行、单请求小 | 合并有 I/O 成本；对象存储可交给服务端多段合并 |
| 服务端复算 SHA-256 | 防止客户端伪造 | 合并时多一次全文件读取（与合并写同时进行，开销可控） |
| 单段 Range | 解析简单，覆盖浏览器常规行为 | 不支持多段 `multipart/byteranges` |
| 预加载 256 KB | 流量可控，起播段覆盖 | 不是完整缓存；真正零等待需要 MSE/HLS |
| LRU 3 段 | 内存有上限 | 连续快速滑动时可能淘汰尚未播放的段 |
| 轮询转码状态 | 实现简单，无长连接 | 有 1.5s 延迟；可换 SSE/WebSocket |
| 本地文件系统 / R2 + Cloudflare CDN | 本地零依赖；R2 持久性/免出网费；CDN 缓存命中后回源大幅减少 | 双模式增加代码分支；公共 CDN 域名适合公开内容，私密需签名/鉴权 |
| 单 worker | 避免 CPU 抢占 | 吞吐低；生产可按 CPU 核数扩容并加队列限流 |

## 7. 验证方法

- **faststart**：读取成品前 128 KB，确认 `moov` 出现在 `mdat` 之前（测试已覆盖）。
- **Range**：`curl -H "Range: bytes=0-1023"` 检查 206、`Content-Range` 与切片长度。
- **预加载取消**：快速连续滑动，观察左下角“已取消”计数增加。
- **Feed 分页**：连续翻页检查无重复、无遗漏，非法游标返回 400。
- **内存**：用大文件上传/播放，观察 API 与浏览器内存不随文件大小线性增长。
- **并发计数**：并发调用播放接口，最终 `play_count` 等于请求数。

## 8. 后续演进

1. 转码产物改为 HLS/CMAF（fMP4 + m3u8），前端用 hls.js/MSE，实现自适应码率与真正按段起播。
2. 存储层替换为 S3/OSS + CDN，`Storage` 抽象已预留替换点。
3. 转码任务增加重试、死信队列与优先级；进度改用 SSE 推送。
4. 上传会话定时清理（过期分片），避免磁盘长期堆积。
5. 增加鉴权、限流、签名 URL，防止盗链与滥用。
6. 指标与链路追踪：上传耗时、转码耗时、首字节时间、Range 命中率。
