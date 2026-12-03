# feed 生产部署

复用服务器上 astro 的 PostgreSQL、Redis 和对外 nginx，只新增 feed 自己的三个容器：

- `feed_api`：FastAPI（不暴露宿主机端口）
- `feed_worker`：Celery + FFmpeg（不暴露宿主机端口）
- `feed_web`：nginx，托管前端并代理 `/api`、`/media`

三个容器都加入 `astro_docker_shared-network`，由 astro nginx 通过
`feed.astromew.com` 反向代理到 `feed_web:80`。

## 首次部署

1. 在服务器创建 `deploy/.env`（参考 `.env.example`），权限 600。
2. 准备数据库：创建 `feed` 库与 `feed` 角色，并从本地导入数据。
3. 在 astro_docker 仓库执行 `./deploy_feed.sh`。

数据库结构由 Alembic 管理。`feed_api` 容器启动时会先执行
`alembic upgrade head`，迁移成功后才启动 API；`feed_worker` 复用同一镜像，
不重复执行迁移。

> **已有数据的线上库首次切换时**：如果库里已经有表但没有 `alembic_version`，
> 先执行一次 `docker compose run --rm feed_api alembic stamp head`，
> 再正常部署。否则 `upgrade head` 会尝试重复建表并失败。
>
> 不要用 `postgres` 用户手动创建 `alembic_version`；如果已经创建，必须执行
> `ALTER TABLE alembic_version OWNER TO feed;`，否则 `feed_api` 会因权限不足启动失败。

## 日常发布

在服务器执行：

```bash
cd ~/code/astro/astro_docker
./deploy_feed.sh
```

脚本会拉取 `~/code/feed` 最新 master，重新构建镜像、启动容器、
校验 nginx 配置后平滑重载。
