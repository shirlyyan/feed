# Ticket：阶段 3 — Feed 游标分页与 HTTP Range 分发

- **日期**：2026-12-02
- **状态**：已完成

## 目标
提供可滑动消费的 Feed 接口，并让多档位 MP4 支持 HTTP Range 分段拉取与封面访问。

## 范围
- `GET /api/feed`：只返回可播放视频，键集游标分页
- `GET /media/videos/{video_id}/{quality}.mp4`：200/206/416
- `GET /media/covers/{video_id}.jpg`：封面
- `POST /api/videos/{video_id}/play`：播放计数原子自增
- 游标编解码与 Range 解析的单元/接口测试

## 不包含
- 多段 Range（`multipart/byteranges`）
- Feed 推荐排序、去重与个性化
- 前端播放器（阶段 4）

## 验收标准
- Feed 按 `created_at DESC, id DESC` 排序，翻页无重复/遗漏
- 未转码或没有 ready 成品的视频不出现在 Feed
- `Range: bytes=0-999` 返回 206、正确 `Content-Range` 与切片内容
- 越界/多段 Range 返回 416，并带 `Content-Range: bytes */size`
- 播放计数并发自增不丢更新
- 测试日志归档至 `test-results/2026-12-02-stage3-feed-range/`

## 验证结果
- `pytest test/backend -v`：15 passed，3 skipped（FFmpeg 相关），退出码 0
- 日志：`test-results/2026-12-02-stage3-feed-range/pytest.log`
