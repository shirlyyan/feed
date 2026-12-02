# Ticket：阶段 1 — 分片上传、秒传校验与落盘

- **日期**：2026-12-02
- **状态**：已完成

## 验证结果
- `pytest test/backend -v`：8 passed，退出码 0
- 日志：`test-results/2026-12-02-stage1-upload/pytest.log`
- 冒烟验证：`/health` 正常，开发库成功创建 3 张表
- 日志：`test-results/2026-12-02-stage1-upload/smoke.log`

## 目标
实现视频分片上传的完整闭环：文件身份校验（秒传/续传判定）、分片落盘、服务端合并、SHA-256 校验、写入视频主表。

## 范围
- 三张表：`videos`、`upload_sessions`、`upload_parts`
- 接口：`/api/uploads/check`、上传分片、合并、查询会话、放弃上传
- 本地目录模拟对象存储：`data/uploads/`、`data/originals/`
- pytest 覆盖：新传、秒传、断点续传、重复分片、哈希不符、非法分片、放弃上传、会话过期

## 不包含
- Celery / FFmpeg 转码（阶段 2）
- Feed 接口与 Range 分发（阶段 3）
- React 界面（阶段 4）

## 验收标准
- 首次上传合并后，原始文件与客户端字节完全一致，`videos.file_hash` 正确
- 同文件二次上传返回 `mode=instant`，不产生新视频记录
- 中断后再次 check 返回 `mode=resume` 与已上传片号
- 声明哈希与合并结果不一致时返回 400，会话标记 failed，不产生视频
- 测试日志归档至 `test-results/2026-12-02-stage1-upload/`
