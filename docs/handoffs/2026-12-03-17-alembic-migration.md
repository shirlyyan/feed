# 交接档案：feed 接入 Alembic

- **日期**：2026-12-03
- **状态**：本地完成并验证，**未提交、未部署**
- **范围**：仅后端数据库迁移，前端无改动

## 一、本次完成

- 后端新增 Alembic 依赖与配置：
  - `src/backend/alembic.ini`
  - `src/backend/migrations/env.py`
  - `src/backend/migrations/versions/20261203_ae835ebe790f_baseline.py`
- baseline revision：`ae835ebe790f`，覆盖 `videos`、`upload_sessions`、`upload_parts`、`video_renditions`。
- 移除了应用启动时的建表逻辑：
  - `app/main.py` 删除 `Base.metadata.create_all()` 与 `ensure_schema()`
  - `app/db.py` 删除 `ensure_schema()`
  - `scripts/seed_demo_videos.py` 删除 `Base.metadata.create_all()`
- `deploy/Dockerfile.backend`：
  - 复制 `alembic.ini`、`migrations/`
  - 启动命令改为 `alembic upgrade head && uvicorn ...`
- 新增迁移冒烟测试：`test/backend/test_migrations.py`
- 更新 `deploy/README.md`、`docs/architecture.md`

## 二、本地数据库状态

- 本地 `feed` 库已执行 `alembic stamp head`，当前版本 `ae835ebe790f`。
- `alembic check` 输出：`No new upgrade operations detected.`
- 现有库备份：`/tmp/feed_before_alembic_20261203.dump`
- 临时库 `feed_alembic_tmp` 已删除。
- 与现有库的 schema 对比：仅列顺序差异（`r2_upload_id` / `r2_key` 位置），结构一致。

## 三、上线前必做（重要）

线上 `feed` 库已经有表，但**没有 `alembic_version`**。如果直接部署，
`feed_api` 启动时的 `alembic upgrade head` 会尝试重复建表并失败。

首次部署前，先对线上库打基线：

```bash
# 在服务器 ~/code/feed/deploy 目录
docker compose run --rm feed_api alembic stamp head

# 确认
docker compose run --rm feed_api alembic current
# 应输出 ae835ebe790f (head)
```

完成后正常部署即可。`feed_worker` 不执行迁移。

## 四、验证结果

- `pytest test/backend -v`：**19 passed**
- 本地 API 启动在 `http://127.0.0.1:8001`（8000 被 seen 后端占用）
- `GET /health` → `{"status":"ok"}`
- `GET /api/feed?limit=2` → HTTP 200，正常返回视频
- 验证日志：`test-results/2026-12-03-alembic-migration/`

## 五、后续开发流程

```bash
cd src/backend

# 修改 ORM 模型后
uv run alembic revision --autogenerate -m "描述"

# 人工检查 migrations/versions/ 下生成的文件
uv run alembic upgrade head

# 检查模型与数据库是否一致
uv run alembic check
```

规范：

- 已提交的迁移文件不修改，变更新增 revision。
- 数据迁移与 schema 迁移尽量分开。
- 种子数据继续用 `scripts/`，不要混进 baseline。

## 六、注意事项

1. 本次改动尚未提交到 Git，部署脚本拉取的是远端代码，需要先提交并推送。
2. 测试夹具 `conftest.py` 仍使用 `drop_all/create_all`，用于测试提速；
   迁移本身由 `test_migrations.py` 单独验证。
3. Docker 中由 `feed_api` 执行迁移，当前是单实例；如果以后扩容多个 API 副本，
   应改为部署阶段单独执行迁移，避免并发。
4. 本地回滚：
   - 数据库恢复：`pg_restore -d feed /tmp/feed_before_alembic_20261203.dump`
   - 迁移回滚：`uv run alembic downgrade base`（会删表，谨慎）

## 七、相关文件

- `src/backend/alembic.ini`
- `src/backend/migrations/`
- `src/backend/app/main.py`
- `src/backend/app/db.py`
- `src/backend/scripts/seed_demo_videos.py`
- `deploy/Dockerfile.backend`
- `deploy/README.md`
- `docs/architecture.md`
- `test/backend/test_migrations.py`
