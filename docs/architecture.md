# 系统架构与目录结构说明

#### 一、目录结构映射（Project Layout）

```text
project-root/
├── CLAUDE.md                        # AI 全局研发规范与红线（每次会话自动加载）
├── docs/
│   ├── spec.md                      # 产品需求规格说明书（SSOT）
│   ├── architecture.md              # 本文件：系统架构、目录职责与接口/存储契约
│   ├── tickets/                     # 垂直切片开发任务单
│   └── handoffs/                    # 跨窗口状态交接历史归档（[YYYY-MM-DD]-[desc].md）
├── src/                             # 业务源码（按需拆分为 backend / frontend / mobile）
├── test/                            # 自动化单元、集成、并发与端到端测试
└── test-results/                    # 测试与压测结果归档（[YYYY-MM-DD]-[desc]/）
```

#### 二、核心文档分工

- `CLAUDE.md`：给 AI 看的全局约束、技术栈配置与验收门禁。
- `docs/spec.md`：记录业务要做什么、不做什么、端角色与验收标准。
- `docs/architecture.md`：记录目录结构、各端/模块职责、技术选型、表结构、缓存 Key 与接口契约。
- `docs/tickets/`：由规格拆解出的独立垂直切片任务单。
- `docs/handoffs/`：跨会话阶段快照，防止上下文丢失。

#### 三、各端与核心模块职责边界

*(待 `/grill-me` 与技术栈确定后补充)*

#### 四、接口、存储与跨端数据契约

*(待架构对齐后补充表结构、缓存 Key、API 契约与状态机定义)*
