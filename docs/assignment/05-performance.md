# 五、性能优化方案及技术取舍说明

## 1. 性能目标

| 目标 | 关键手段 |
|---|---|
| 上传不因大文件阻塞 API | 分片上传 + 异步转码 |
| 重复文件不浪费带宽 | 文件级 SHA-256 秒传 |
| 起播快 | faststart + HTTP Range（当前 360p，档位结构可扩展） |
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

当前 `LADDER` 只配置了 360p，所以所有视频只生成 360p；规则本身支持多档位，扩展 720p/1080p 后会按源短边过滤，避免无意义的上采样，节省 CPU、存储与带宽。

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

### 4.3 按网络 / 内存 / 屏幕封顶选档

前端不写死某一个清晰度，而是先算一个上限，再在可用档位里取最高的一档：

```js
// lib/playback.js:12
function qualityCap() {
  if (connection?.saveData || LOW_NETWORK.has(connection?.effectiveType)) return 360;
  const memory = navigator.deviceMemory ?? 4;
  if (memory <= 2) return 360;
  if (window.innerWidth >= 1024 && memory >= 4) return 1080;
  return 720;
}

// lib/playback.js:31
const withinCap = renditions.filter((r) => shortSide(r) <= cap);
return withinCap[0]?.url ?? renditions.at(-1)?.url;
```

- 弱网 / 省流量 / 低内存 → 最高 360p
- 手机 / 平板 → 最高 720p
- 大屏桌面 → 最高 1080p
- 当前后端只生成 360p，所以实际都会落到 360p；增加档位后这段逻辑无需修改。
- 码率切换发生在视频与视频之间，不做同一条流内 ABR。

### 4.4 预加载 256 KB + 取消 + LRU

- 只预取后第 2、3 条视频的前 256 KB（下一条由 `<video preload="auto">` 自己负责），覆盖大多数 MP4 的起播所需头部数据。
- 当前项变化或组件卸载时，effect 清理函数 abort 上一轮的在途请求，避免连续滑动产生无效流量；缓冲门控关闭只暂停开始下一段。
- LRU 最多 3 段，内存有上限；命中时先删再插，保持最近使用顺序。
- 页面左上角展示缓存段数、完成数、中断数、跳过数和缓存字节数，便于面试现场演示。
- 计数口径：`completed` 是成功完成的预取，`aborted` 只统计真实被中断的在途请求，`skipped` 是因缓存命中或没有可用档位而未发起，不把 effect 重建算成取消。

左上角诊断栏各字段含义：

| 显示 | 含义 | 变化规则 |
|---|---|---|
| `缓存 N 段` | 当前 LRU 中的片段数，最多 3 段 | 预取成功 +1；超过 3 段淘汰最旧；滑动时可能被淘汰 |
| `完成 N` | 打开页面以来成功完成的预取总数 | 每次 256 KB 预取成功 +1，累计值，不因淘汰减少 |
| `中断 N` | 真实被 abort 的在途请求数 | 换视频/卸载时若请求正在下载则 +1；空闲时不增加 |
| `跳过 N` | 本应预取但未发起的次数 | 命中 LRU 缓存，或视频没有可用档位时 +1 |
| `N KB` | 当前 LRU 缓存占用的字节数 | 各片段 `blob.size` 之和，淘汰后减少 |
| `失败 N` | 预取失败次数，仅大于 0 时显示 | 网络错误或非 Abort 异常 +1 |

示例：

```text
缓存 2 段 · 完成 2 · 中断 0 · 跳过 0 · 512 KB
```

表示当前缓存 2 个 256 KB 片段，累计成功 2 次，没有在途请求被中断，也没有缓存命中或无效档位。

代价：当前 `<video>` 仍直接播放完整 URL，预加载段主要起“热身浏览器缓存 + LRU 记账”作用；真正的“部分字节直接起播”需要 MSE/HLS。

### 4.5 只播放当前项

`IntersectionObserver`（阈值 0.6）判定当前可见 slide；离开的 slide 暂停并归零。避免多个 `<video>` 同时解码，降低 CPU/GPU 与内存占用。

配合 `scroll-snap-type: y mandatory` 与 `scroll-snap-stop: always`，滑动定位稳定，减少“半屏卡住”的状态。

### 4.6 长时间连续滑动的稳定性

当前已做：

- 只有当前 slide 播放，离开的 slide 暂停并归零。
- 只挂载前后各 2 条 `<video>`，其余显示封面，避免解码器和网络请求无限增长。
- 预加载 LRU 最多 3 段，滑动时立即 abort 旧请求。
- Feed 游标分页，避免深 OFFSET。

已知限制：

- `useFeed` 的 `items` 数组只增不减，`FeedTab` 会为每条 item 保留 slide DOM。
- 视频元素有窗口回收，但 slide 容器和封面图没有回收；长时间连续滑动（数百条以上）内存仍会增长。

下一步：

- 虚拟列表或窗口裁剪：只保留当前索引附近的 N 条 slide，离开窗口的 item 从数组中移除。
- 为封面图加 `loading="lazy"` / `decoding="async"`，进一步降低解码开销。

> 面试时可以主动说明这块边界：当前实现覆盖了“播放器资源回收”，但没有做“Feed 列表虚拟化”。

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
| MP4 + faststart（当前 360p） | 实现简单，直接演示 Range 与字节段预加载 | 当前无多档位可选，也无流内自适应码率；HLS/DASH 更灵活但链路长 |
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
- **预加载取消**：快速连续滑动，观察左上角“中断”计数增加；不滑动时该计数应保持稳定。
- **Feed 分页**：连续翻页检查无重复、无遗漏，非法游标返回 400。
- **内存**：用大文件上传/播放，观察 API 与浏览器内存不随文件大小线性增长。
- **并发计数**：并发调用播放接口，最终 `play_count` 等于请求数。

### 实测数据

Playwright 限速 **1.5 Mbps / 150 ms RTT**，约每 2 秒滑一条：

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| TTFF 平均 | 2736 ms | 1089 ms |
| TTFF 中位数 | — | 11 ms |
| TTFF 最大 | 9089 ms | 4244 ms |
| 卡顿 | 5 次 / 13.6 s | 0 次 |

关键变化是“缓冲门控”：当前视频缓冲领先不足时不预热下一条，避免下一条抢带宽把当前首帧拖长。

## 8. 后续演进

1. 转码产物改为 HLS/CMAF（fMP4 + m3u8），前端用 hls.js/MSE，实现自适应码率与真正按段起播。
2. 存储层替换为 S3/OSS + CDN，`Storage` 抽象已预留替换点。
3. 转码任务增加重试、死信队列与优先级；进度改用 SSE 推送。
4. 上传会话定时清理（过期分片），避免磁盘长期堆积。
5. 增加鉴权、限流、签名 URL，防止盗链与滥用。
6. 指标与链路追踪：上传耗时、转码耗时、首字节时间、Range 命中率。
