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

## 日常发布

在服务器执行：

```bash
cd ~/code/astro/astro_docker
./deploy_feed.sh
```

脚本会拉取 `~/code/feed` 最新 master，重新构建镜像、启动容器、
校验 nginx 配置后平滑重载。
