# 项目记忆

> 本文件与 `AGENTS.md` 保持同步，是 Claude Code 自动加载的核心项目记忆。

## 输出约定

**所有输出必须使用中文**，包括：
- 回复用户的文本内容
- 代码注释（Python/JavaScript等）
- 提交信息
- 文档标题与正文
- 提示词与说明文字

## 仓库指南

### 项目结构与模块组织

**后端 (FastAPI + Python 3.13)** 位于 `src/`：
- `core/` — 共享基础设施：配置 (pydantic-settings)、依赖注入 (`deps.py`：`get_db`、`get_current_user`、`PageParams`)、异常、日志、基类 (Model、Repository、Schema)
- `infra/` — 数据库 (SQLAlchemy 2.0 async)、缓存、MinIO 客户端。本地开发免 Docker：`config.py:DATABASE_URL` 硬编码 `sqlite+aiosqlite:///./rongchuang.db`，缓存用 fakeredis（内存实现，接口与 Redis 一致）；`docker/docker-compose.yaml` 仅提供可选的 MySQL/Redis/MinIO 真实服务
- `modules/` — 功能模块 (user、auth、captcha、permission、role、provider、model、prompt、knowledge、tool、agent、rbac)，每个模块五件套：`model.py` (ORM)、`schema.py` (Pydantic)、`repository.py`、`service.py`、`api.py`；全部路由挂载在 `/api/v1` 前缀下
- `rbac/` — 授权内核：`model.py` 是**权限目录（56 条）、预置角色（admin/operator/viewer）与角色权限映射的唯一来源**，`deps.py:require_permission(code)` 供各业务路由挂权限，`api.py` 提供 `GET /api/v1/auth/permissions` 权限下发
- `middlewares/` (LoggingMiddleware)、`utils/` (jwt_utils、password_utils)、`main.py` (应用工厂：lifespan、CORS、路由注册、异常处理器)

**前端 (React 19 + TypeScript + Vite)** 位于 `app/`：
- `src/pages/` 模块页面、`src/services/` API 层 (`VITE_USE_MOCK` 切换 mock/真实)、`src/components/ui/` shadcn/Radix 组件、`src/layouts/` DashboardLayout；路径别名 `@/*` → `./src/*`

**引导脚本** (根目录)：`start.bat` 一键启动、`bootstrap_db.py` 建库/迁移/损坏时备份重建、`init_data.py` 演示数据 (幂等)。演示账号 `admin` / `operator` / `viewer`，密码均为 `123456`（角色同名；`admin` 为超管，`operator` 37 条权限，`viewer` 12 条只读）。`start.bat` 必须保持 **GBK 编码 + CRLF 换行**，否则 CMD 解析错乱；改动它要用能保留编码的方式（例如 Python 以 `encoding='gbk', newline=''` 读写），不要按 UTF-8 写入。

- `start.bat` 第 [1/5] 步会真正执行一次 `.venv\Scripts\python.exe` 来验活，而不是只判断文件是否存在：venv 的 python.exe 绑定创建它的解释器绝对路径，项目被整体拷到另一台机器后会出现"文件在、跑不起来"（退出码 103），此时脚本自动删除并重建 `.venv`。

### 构建、测试与开发命令

| 任务 | 命令 |
|------|------|
| 一键启动 (前后端+数据库) | `start.bat` |
| 后端开发服务器 | `uvicorn src.main:app --port 8080 --reload` |
| 前端开发服务器 | `cd app && npm run dev`（本机执行策略禁 npm.ps1 时用 `npm.cmd run dev`） |
| 前端构建 | `cd app && npm run build` |
| 前端代码检查 | `cd app && npm run lint` |
| 前端授权自测 | `cd app && npm run test:rbac` |
| 重建权限种子 (56 权限 / 3 角色 / 3 账号) | `python init_data.py --force-auth` |
| 运行后端测试 | `pytest` |
| 运行单个测试 | `pytest test/test_jwt.py::test_encode_jwt` |
| 生成数据库迁移 | `alembic revision --autogenerate -m "msg"` |
| 应用数据库迁移 | `alembic upgrade head`（`env.py` 复用 `settings.DATABASE_URL`） |
| 启动可选基础设施 | `docker compose -f docker/docker-compose.yaml up -d` |
| 产物入库：审核 → 提交 → 推送 (项目级通用命令) | `rongchuang-review-commit-push`（见"项目级通用命令"一节） |

### 代码风格与命名约定

**后端 (Python)**：
- 遵循 PEP 8 / PEP 257，必须使用类型提示 (Pydantic v2、SQLAlchemy 2.0 类型化)
- 通过 `Depends` 依赖注入；自定义异常 `BizException(code, message)` (core/exceptions.py)

**前端 (TypeScript/React)**：
- ESLint 扁平配置 (`eslint.config.js`)：`js.configs.recommended`、`tseslint.configs.recommended`、`react-hooks`、`react-refresh`
- TypeScript 严格模式 (`tsconfig.app.json`)：`strict`、`noUnusedLocals`、`noUnusedParameters` 均为 true
- 组件 PascalCase、单文件一组件；服务文件导出单例；API 类型镜像后端 Pydantic Schema

### 测试指南

- 后端：pytest + pytest-asyncio，测试在 `test/`；异步测试需 `@pytest.mark.asyncio` 装饰器（无全局 pytest 配置文件）
- 前端：暂未配置测试运行器 (Vitest/Jest 尚未引入)

### 提交与 PR 规范

提交为单行中文摘要（如 "知识库文件上传完成"、"rbac 模块基础功能完成"）。分支命名 `Feat_xxx`；PR 流程：Fork → 功能分支 → 提交 → 创建 PR。

### 环境与配置

- 复制 `.env.example` → `.env`；设置经 `BaseSettings` 加载，`core/config.py:get_settings()` 为 `lru_cache` 单例
- `requirements.txt` 是 **UTF-16 LE + BOM**（PowerShell 重定向留下的），pip 能正常解析；用脚本改它要按同一编码读写，按 UTF-8 读会直接报解码失败
- 对象存储依赖 `minio`（`src/infra/minio_client.py` 在模块顶层 import，缺失会让后端启动即崩）。本地没有跑 MinIO 服务时不影响启动：`main.py` 的 `ensure_bucket_exists()` 包在 try/except 里，只会记一条日志、后端照常就绪，仅知识库文件上传不可用
- 前端：`app/.env.local` 当前设 `VITE_API_BASE=http://localhost:8080/api/v1`、`VITE_USE_MOCK=false`（代码默认值为 `/api`，且 USE_MOCK 仅在显式为 `'false'` 时关闭）

### 关键模式

- **Repository 模式**：`BaseRepository[T]` 提供 CRUD + `get_page(offset, limit, keyword, search_fields)`
- **Service 模式**：Repository 之上的薄层，负责 ORM → Pydantic Schema 转换
- **版本控制**：Agent 用语义化版本字符串 (`v1.0`)；发布创建 `AgentVersion` 快照
- **认证**：JWT 置于 `Authorization: Bearer <token>`，在 `deps.py:get_current_user()` 验证
- **授权**：路由挂 `Depends(require_permission("模块:操作"))`（超管直接放行，越权 `BizException(403)`）；权限每请求实时聚合、不写进 JWT；前端登录后拉 `GET /api/v1/auth/permissions` 缓存到 `localStorage.user_permissions`，菜单按 `permission` 字段过滤、写操作按钮包 `<Authorized code=...>`（无权限不渲染）
- **分页**：`PageParams` → `PageResult<T>` (items、total、page、page_size)

## 项目级通用命令：`rongchuang-review-commit-push`

以后**所有生成的产物**都要走这条入库流程；用户只需给出这一条命令。定义在 `.claude/commands/rongchuang-review-commit-push.md`，两个审核子智能体定义在 `.claude/agents/`。

1. **双子智能体并行审核**（必须在同一条消息里同时发起，不可串行、不可合并成一个）：
   - `AI-Review-Agent`（`.claude/agents/AI-Review-Agent.md`）——"你帮我审查一遍"：实现者/工程视角，查正确性、项目规范一致性、破坏性风险、安全、测试、提交卫生。
   - `My-Review-Agent`（`.claude/agents/My-Review-Agent.md`）——"我自己审查一遍"：需求方验收视角，查需求是否逐条兑现、范围外改动、可用性、与现有系统契合、上库风险。
   - 给两者的 brief 一致且**不含主智能体的结论**，保证两路审核独立。
   - **两方均 PASS 才允许提交**；任一方 FAIL 则停止，先汇报阻塞问题并修复，未经用户同意不得带 FAIL 提交。
2. **提交到本地 git**：commit 消息**由用户指定**，未给出时必须询问，禁止自行编造；提交前排除临时文件、数据库文件、密钥等不应入库的内容；消息风格为单行中文摘要。
3. **推送到远程 GitHub**：`git push origin <当前分支>`，远程 `origin` = `https://github.com/zhouzhengjeff/agent-master-1217.git`。

## Claude Code 配置

- 配置模板：`settings.example.json`，本地生效需 `cp settings.example.json settings.json`
- `settings.example.json` 定义了：
  - `permissions.deny`：拒绝危险操作、读取 `.venv/` `.idea/`
  - `permissions.allow`：允许运行项目解释器、包管理器、git 只读命令
  - `env`：项目所需环境变量（如 PYTHONPATH、NODE_PATH）
- 本地覆盖：编辑 `settings.json`，已在 `.gitignore` 忽略

## 记忆层级

| 优先级 | 文件 | 用途 |
|--------|------|------|
| 1 (最高) | `CLAUDE.md` (根目录) | 项目核心记忆，Claude Code 自动加载 |
| 2 | `.claude/CLAUDE.md` | 扩展记忆 |
| 3 | `~/.claude/CLAUDE.md` | 用户级记忆 |
| 4 | 企业级记忆 | 组织级配置 |

## 相关文件

- `README.md`：项目说明
- `AGENTS.md`：仓库指南（与本文件同步维护，改动需两边一致）
- `settings.example.json`：Claude Code 配置模板
- `.claude/commands/rongchuang-review-commit-push.md`：产物入库命令（审核 → 提交 → 推送）
- `.claude/agents/AI-Review-Agent.md`、`.claude/agents/My-Review-Agent.md`：并行审核子智能体定义
