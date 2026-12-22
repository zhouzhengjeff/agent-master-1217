# RBAC 前端授权测试报告

- **测试对象**：融创 Agent 前端 RBAC 授权功能
- **测试日期**：2026-12-22
- **测试环境**：Windows 11、Node.js v26.15.0、npm 11.21.3、React 19 + TypeScript + Vite
- **测试脚本**：[rbac-mock-test.mjs](../../../app/scripts/rbac-mock-test.mjs)
- **测试用例**：[rbac-test-cases.md](./rbac-test-cases.md)

## 1. 结论摘要

RBAC 前端授权实现已完成：权限目录、权限缓存、Mock 权限注入、菜单过滤、按钮权限门、登录后权限拉取、业务码 401/403 分流均已接入。页面共使用 53 处 `<Authorized>`，涉及 21 个页面文件，所有显式权限编码均来自前端 56 条权限目录。

`npm run test:rbac` 已实际执行：**9 个用例全部通过**。`npm run build` / `npm run lint` 仍被仓库既有的 mock 与 types 类型漂移阻断，错误全部落在本次未改动的文件里（详见第 2 节与第 4 节）。

## 2. 验证结果

| 检查项 | 结果 | 说明 |
|---|---|---|
| `npm run test:rbac` | **9 passed / 0 failed** | 目录 56 条且与后端逐字一致；`Authorized` 编码全部在目录内；缓存/超管/脏数据/401-403 分流断言通过 |
| 前端权限目录 | 通过 | `permissions-catalog.ts` 56 条，与后端 `src/modules/rbac/model.py` 逐字一致（脚本断言 + 独立比对双重确认） |
| mock 权限目录 | 通过 | `mock/data/system.ts` 由 56 条目录派生，角色权限集 admin 56 / developer 34 / operator 37 / viewer 12，无 `*` 通配码，角色引用的编码全部命中目录 |
| 按钮权限门完整性 | 通过 | 53 处 `<Authorized>`，21 个页面文件；未发现 `localStorage.getItem('token')` |
| 菜单守卫实现 | 通过 | 缺省权限保留；系统子项过滤；全隐时“系统设置”不渲染；面包屑使用完整数组 |
| 登录权限拉取 | 通过 | `apiClient.get('/auth/permissions')` 后写入 `permissionStore` |
| 401/403 分流 | 通过 | 401 清理 token/权限并跳转；403 抛出错误且不清理 token |
| Mock 登录 | 通过 | 灌入 `ALL_PERMISSION_CODES` 与超管标记，登出清权限 |
| `npm run build` | 未通过（基线阻断） | 实测 163 处 `error TS`，全部位于本次未改动的 `services/mock/*`、`pages/analytics/*`、`pages/conversation/*`、`pages/system/{Audit,ApiKeys,Alerts}` 等；RBAC 相关文件无新增错误 |
| `npm run lint` | 未通过（基线阻断） | 实测 94 problems（70 errors / 24 warnings），输出中不含任何 RBAC 相关文件 |

## 3. 本次修复的边界问题

1. JWT 三段式 token 的 payload 缺少 `exp` 时按无效 token 处理，避免过期感知绕过。
2. 权限缓存 JSON 非法或缺少 `permissions` 数组时移除 `user_permissions`，让补拉逻辑重新获取权限。
3. 权限准备完成后，系统子菜单全部不可见时不再残留“系统设置”标题。
4. 行内操作继续使用既有表格列结构或固定宽度策略，隐藏按钮不会改变操作列布局。
5. mock 权限目录不再自写 25 条旧编码，改为由 56 条目录派生；`role-001` 的 `['*']` 通配换成 56 条实码。
6. 测试脚本修正两处自身缺陷：后端目录路径改指 `src/modules/rbac/model.py`、只截取 `PERMISSION_CATALOG` 元组块；修复递归拼接把子目录字符串拆成字符的 bug（此前 `Authorized` 统计恒为 0）。

## 4. 未覆盖/不在范围内

- 未增加前端路由级 403 页面，符合项目计划 N5。
- 未为当前不存在的知识库分段删除按钮增加伪造入口。
- 未修改 `App.tsx` 与 `AuthGuard.tsx` 的路由结构。
- 未新增测试依赖。
- `npm run build` / `npm run lint` 的历史类型债（mock 层与 `services/types` 迁移不一致）本次不修，已与用户确认；不影响 `npm run dev` 与授权链路运行。

### 遗留项（需单独排期，本批未做）

| 遗留 | 说明 |
|---|---|
| 菜单/按钮可见性缺浏览器级证据 | 现有证据是 `npm run test:rbac` 的脚本级断言 + 静态审计；`frontend-menu-guard-plan` Task 2 要求的"撤掉 viewer 的 `knowledge:read` 后重登看菜单消失"尚无浏览器实录 |
| `create_all` 建库与迁移不同构 | ORM 未表达 C3 的 12 条 CHECK 与 C2 的两条部分唯一索引，`bootstrap_db.build_fresh()` 建出的库只有外键 RESTRICT，与 `alembic upgrade head` 的库仍有差异 |
| 编辑供应商会清空已加密 api_key | `Providers.tsx` 表单以空串回填并整表提交，后端把 `''` 视为"更新为 None"，只改描述也会丢 Key；加密入库后该隐患影响更大 |

## 5. 本地复现命令

```bash
cd app
npm run test:rbac
```
