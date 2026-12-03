# Alembic 接入验证记录

- 日期：2026-12-03
- 范围：feed 后端数据库迁移切换

## 变更

- 新增 `src/backend/alembic.ini`、`src/backend/migrations/`
- baseline revision：`ae835ebe790f`
- 移除应用启动时的 `Base.metadata.create_all()` 与 `ensure_schema()`
- 种子脚本不再建表，需先执行迁移
- Docker 镜像启动时先执行 `alembic upgrade head`

## 验证步骤

```bash
# 1. 备份现有库
docker exec pgsql pg_dump -U postgres -d feed -Fc > /tmp/feed_before_alembic_20261203.dump

# 2. 临时空库生成并执行 baseline
feed_alembic_tmp -> alembic upgrade head
# 生成 4 张业务表 + alembic_version

# 3. 现有库标记基线
uv run alembic stamp head

# 4. 模型与数据库一致性
uv run alembic check
# 输出：No new upgrade operations detected.

# 5. 全量测试
uv run --project src/backend pytest test/backend -v
# 19 passed
```

## 接口验证

- 后端以 8001 端口启动（8000 被 seen 后端占用）
- `GET /health` → `{"status":"ok"}`
- `GET /api/feed?limit=2` → HTTP 200，返回 2 条视频

## 回滚

- 数据库备份：`/tmp/feed_before_alembic_20261203.dump`
- 迁移回滚：`uv run alembic downgrade base`
