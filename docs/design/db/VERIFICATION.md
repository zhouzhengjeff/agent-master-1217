# Schema 设计验证记录

分两轮验证：第一轮在 `rongchuang.db` 的**副本**上试建（确认设计可执行）；第二轮把迁移 **M1+M2 正式应用到真实库**并复测。两轮结果如下。

## 1. 已正式应用的迁移

两条迁移已应用到 `rongchuang.db`：

**`3d225411f548_m1_m2_索引补齐与版本约束.py`**（Revises `d858feccac09`）

- M1：17 条索引（外键 + 高频筛选列）
- C1：`uq_agent_version (agent_id, version)`、`uq_prompt_version (prompt_id, version)`——SQLite 侧通过 `batch_alter_table` 表重建落地（SQLite 不支持 `ALTER TABLE ADD CONSTRAINT`）
- M2：`uq_agent_current` / `uq_prompt_current` 部分唯一索引（SQLite 分支；MySQL 分支用生成列 `current_marker`，本机无 MySQL 实例未实测）

**`5b3af842ea57_c3_c4_sqlite_状态check与供应商restrict.py`**（Revises `3d225411f548`）

- C3：12 条枚举 CHECK（7 张表的 status + provider.type / agent.type / tool.type / kb.chunk_method / kb.retrieval_strategy）
- C4：`models.provider_id` 外键 `ON DELETE CASCADE` → `RESTRICT`，与 `ck_models_status` 合并成对 models 的一次表重建
- SQLite 侧要点：batch 重建需传 `naming_convention`，其中 `fk` 模板用于定位既有匿名外键（反射名为 `fk_models_provider_id`）；`ck` 模板必须写 `"%(constraint_name)s"` 直通——若用 `ck_%(table_name)s_%(constraint_name)s` 会把 `ck_agents_status` 双重前缀化成 `ck_agents_ck_agents_status`，downgrade 即失配（副本试验中实际踩到，已修正后重跑）

应用后实库状态：alembic head = `5b3af842ea57`，21 个非自动索引，7 张表带 CHECK，models 外键为 RESTRICT，数据行数不变（users 3 / models 10 / agents 4 / agent_versions 4 / segments 8）。

**`0d5e3b3e5bf3_d5_回填加密存量api_key.py`**（Revises `5b3af842ea57`，见 §7）

迁移前备份：`rongchuang.db.bak_20261218_161221`（M1/M2 前）、`rongchuang.db.bak_20261219_1630`（C3/C4 前），均在 gitignore 内。

C3/C4 副本验证流程：`docs/design/db/_scratch/run_alembic_on_copy.py`（把 `get_settings` 补丁为指向副本库后走 alembic 完整链路）+ `inspect_after_c34.py`（结构断言 + 负向测试）。upgrade 与 downgrade 都在副本上完整跑通后才应用到真实库。

## 2. 约束生效性（对真实库的负向测试，全程 rollback）

| 用例 | 结果 |
|---|---|
| 重复 `(agent_id, version)` = agent 1 / v1.2 | REJECTED — UNIQUE 生效 |
| agent 1 出现第二条 `is_current=1` | REJECTED — 部分唯一索引生效 |
| `segments` 引用不存在的 `document_id=99999` | REJECTED — FOREIGN KEY 生效（需 `PRAGMA foreign_keys=ON`） |
| 删除仍有会话的 Agent / 会话级联消息 | 在副本上验证过：RESTRICT 拒绝、CASCADE 生效（conversations 表本期未正式建立） |
| `conversations.status='weird'` / `satisfaction=9` / `messages.role='robot'` | REJECTED — CHECK 生效（副本上验证；新表本期未正式建立） |
| 删除 `model_providers` 中仍被 models 引用的行 | REJECTED — `FOREIGN KEY constraint failed`（RESTRICT 生效，C4 已完成） |

## 3. 索引效果（同一查询在改造前后的执行计划）

| 查询 | 改造前 | 改造后（实库复测） |
|---|---|---|
| `segments WHERE knowledge_base_id=?` | `SCAN segments` | `SEARCH ... USING INDEX ix_segments_kb_id` |
| `segments WHERE document_id=? ORDER BY position` | `SCAN segments` + `USE TEMP B-TREE FOR ORDER BY` | `SEARCH ... USING INDEX ix_segments_document_id_position`（排序一并省掉） |
| `agent_versions WHERE agent_id=?` | `SCAN agent_versions` | `SEARCH ... USING INDEX ix_agent_versions_agent_id` |
| `documents WHERE knowledge_base_id=?` | `SCAN documents` | `SEARCH ... USING INDEX ix_documents_knowledge_base_id` |
| `models WHERE provider_id=?` | `SCAN models` | `SEARCH ... USING INDEX ix_models_provider_id` |

这五条对应实际接口 `GET /knowledge-bases/{id}/segments`、`GET /knowledge-bases/{id}/documents`、`GET /agents/{id}/versions`，此前全部全表扫描。

## 4. PRAGMA foreign_keys 修复验证（含一次踩坑）

`src/infra/database.py` 的 connect 事件把 SQLite 连接的 `PRAGMA foreign_keys` 置 ON。经应用引擎实测：`PRAGMA foreign_keys = 1`。

踩坑记录：初版事件用 `dbapi_connection.__class__.__module__` 是否以 `sqlite3` 开头来判断——**错误**。异步引擎下 aiosqlite 的适配对象模块名是 `aiosqlite.*`，判断永远不成立，事件静默失效。正确做法是判断 `engine.dialect.name == "sqlite"`。若按错误的判断部署，ADR-0001 的修复等于没做。

## 5. 迁移过程中发现并清理的孤儿索引

第一次 `alembic upgrade head` 失败：`index ix_agent_versions_agent_id already exists`，但 `alembic_version` 仍停在旧 head——SQLite DDL 非事务性，失败的运行留下了部分已建的对象。清理孤儿索引后重跑成功。教训：SQLite 上迁移失败后不能直接重跑，必须先核对实库对象与 `alembic_version` 是否一致。

## 6. 回归测试

`pytest`（当前基线）：**148 passed / 1 skipped**。skip 为 `test_file_uploader.py`（依赖本机 MinIO 与另一台机器的样例文件）；`test_jwt.py::test_my_token` 的硬编码过期 token 已改为现场签发。

## 7. D5：`api_key` 加密回填

迁移 `0d5e3b3e5bf3_d5_回填加密存量api_key.py`（Revises `5b3af842ea57`）已应用到实库，alembic head 随之为 `0d5e3b3e5bf3`。

- 实现：`src/utils/crypto_utils.py` 用 Fernet 加解密，密文加 `enc:` 前缀以便与历史明文区分；密钥取 `ENCRYPTION_KEY`，为空时回退到内置开发密钥并记 warning（`.env.example` 已注明生产必须外置）
- 回填：迁移把 `model_providers.api_key` 中未带 `enc:` 前缀的历史明文加密；downgrade 仅在密文可用同一密钥解开时还原
- 实测：5 条 provider 记录的 `api_key` 均为 `enc:` 开头；`ProviderRead` 不回传 `api_key`，密文不外泄

## 8. 未覆盖的验证（后续补）

- MySQL 方言：本机没有运行 MySQL 实例，迁移中的 MySQL 分支（生成列 `current_marker`、外键 RESTRICT 改造）未在真实 MySQL 上执行过。
- 数据量效应：演示数据最大表仅 10 行，只能证明执行计划从 SCAN 变 SEARCH，真实收益需数据量上来后用 `EXPLAIN ANALYZE` 复测。
- `keyword` 模糊搜索（`LIKE '%kw%'`）：未测。前置通配符使 B-tree 用不上索引，属已知上限（开放项 O5）。

## 9. 复现方式

副本试验（不碰真实库）：

```bash
cp rongchuang.db docs/design/db/_scratch/rc_test.db
.venv/Scripts/python.exe -c "
import sqlite3
c = sqlite3.connect('docs/design/db/_scratch/rc_test.db')
c.executescript(open('docs/design/db/_scratch/apply_sqlite_test.sql', encoding='utf-8').read())
"
```

真实库迁移：`.venv/Scripts/python.exe -m alembic upgrade head`（回滚：`alembic downgrade -1`）。
