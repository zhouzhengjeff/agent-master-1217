# SQLite 默认不启用外键约束，必须显式打开并作为双方言策略的一部分

`PRAGMA foreign_keys` 在实库 `rongchuang.db` 实测返回 `0`，`src/infra/database.py` 也没有任何 connect 事件去打开它。结果是：ORM 里所有 `ondelete="CASCADE"` / `"SET NULL"` 声明在默认开发库中完全不被数据库执行——级联只靠 SQLAlchemy 的 `cascade="all, delete-orphan"`，而它仅在被删对象已被 session 加载时生效。直接 `DELETE FROM knowledge_bases WHERE id=?` 会留下孤儿 `documents`/`segments`。

决定：在 `src/infra/database.py` 增加 connect 事件，对 SQLite 连接执行 `PRAGMA foreign_keys=ON`；同时把"所有外键约束必须在数据库层真正生效"作为设计前提，不再依赖 ORM 级联作为唯一防线。

## Considered Options

- 只用 ORM 级联（现状）：被否决。它不能防裸 SQL、不能防批量删除，也无法表达 RESTRICT。
- 换用 PostgreSQL 单一方言：被否决。项目要同时支持 SQLite（本地免 Docker）与 MySQL（`docker-compose` 可选），且 PRD 已把双方言写进基础设施事实。

## Consequences

- 打开后，既有数据里若存在孤儿行会立即导致相关操作失败。实测当前库无孤儿（`segments→documents` 0 条、`models→providers` 0 条），因此可以直接打开。
- 任何"删父本"的行为语义从此真正受数据库约束，`ON DELETE` 策略必须逐条裁定（见 DATABASE_DESIGN.md §2.3）。
