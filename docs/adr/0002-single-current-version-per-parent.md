# "每个 Agent/Prompt 最多一条当前版本"用方言各自的机制强制，而非统一写法

现有 `agent_versions.is_current` / `prompt_versions.is_current` 只是一个普通布尔列，靠 `clear_current()` 在应用层先清后置来保证单例。并发发布、或 `clear_current` 与 `create` 之间出错，都会留下两条 current。数据库层没有任何约束。

决定：把这条不变式下沉到数据库，但**接受它在 SQLite 与 MySQL 上写法不同**：

- SQLite：部分唯一索引 `CREATE UNIQUE INDEX uq_agent_current ON agent_versions (agent_id) WHERE is_current = 1;`（已在副本上验证生效）
- MySQL：无部分索引 → 加生成列 `current_marker BIGINT GENERATED ALWAYS AS (IF(is_current, agent_id, NULL)) STORED` + `UNIQUE(current_marker)`（NULL 不参与唯一性，因此非当前版本不受约束）

并且这条约束**只写在 Alembic 迁移里，不写进 ORM 的 `__table_args__`**。原因：SQLAlchemy 的方言专属参数（如 `sqlite_where`）在非目标方言下会被忽略，`Index("uq_agent_current", "agent_id", unique=True, sqlite_where=...)` 在 MySQL 上会退化成 `UNIQUE (agent_id)` —— 即"每个 Agent 只允许存在一条版本记录"，直接把功能破坏掉。方言敏感的东西留在迁移层，按 `op.get_bind().dialect.name` 分支生成。

代价：`alembic revision --autogenerate` 看不到这个索引，会提议 drop 它。因此 M2 必须手写并复核，不能用 autogenerate 直接产出。

## Considered Options

- `UNIQUE (agent_id, is_current)`：被否决。`is_current=0` 会出现多行，直接冲突。
- 触发器：被否决。MySQL/SQLite 触发器语法与执行时机差异大，且 Alembic 迁移里维护触发器可移植性最差。
- 只在应用层保证（现状）：被否决。`clear_current()` 与插入不在同一原子约束内，且无法防直接写库。
- 让主表持有"当前版本 id"列、版本表不再有 `is_current`：更干净，但要改所有读写路径与前端契约，改动面过大，本期不做。

## Consequences

- Alembic 迁移必须按 `op.get_bind().dialect.name` 分支生成两种 DDL。这是本项目双方言下少数必须分叉的地方之一，写下来以免后人把它当 bug"修正"成统一写法。
- MySQL 侧多一列存储，且该列由数据库计算，ORM 不应写它。
