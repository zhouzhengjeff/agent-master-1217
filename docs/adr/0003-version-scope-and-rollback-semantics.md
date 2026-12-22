# 版本快照只存"可回滚的内容"，不存整行；回滚不新增版本记录

`agent_versions` 只保存 `config` 的副本，`prompt_versions` 只保存 `content` 的副本；主表上其余字段（name/description/type/status/统计指标）不进快照。`rollback()` 的行为是：把目标版本标记为 current，并把它的 `config`/`content` 覆盖回主表——**不创建新的版本行**。

这两点都是刻意的，不是待修的简化：

- 快照的职责是"可回滚的内容变更"，不是"任意时点的完整审计镜像"。name/description 之类的元数据变化不需要回滚能力，把它们塞进快照会让每次发布都复制整行，且回滚时语义模糊（要不要连名字一起回滚？）。
- 回滚不新增记录，意味着版本历史是"发布序列"而不是"操作序列"。回滚到 v1.1 后，主表 `version` 变回 `v1.1`，历史里仍然是那几条发布记录。若要追溯"谁在何时回滚过"，那是审计日志（`audit_logs`）的职责，不是版本表的职责。

## Considered Options

- 快照存整行：被否决。回滚语义不清，存储翻倍，且统计类字段（`success_rate`、`call_count_7d`）回滚无意义。
- 回滚生成新版本行（如 `v1.3 (rollback to v1.1)`）：被否决。它会让版本号单调递增的假设失效，且 `_next_version()` 与 `UNIQUE(agent_id, version)` 的组合需要额外处理。
- 事件溯源（每次改动一条事件）：被否决。当前需求不需要逐改动回放。

## Consequences

- 需要"完整历史状态"的场景必须走 `audit_logs.before_values` / `after_values`，不能指望版本表。
- 新增的 `UNIQUE (agent_id, version)` 约束（见 ADR-0002 与迁移 M2）与"回滚不新增行"是相容的：回滚不产生新的版本标识。
