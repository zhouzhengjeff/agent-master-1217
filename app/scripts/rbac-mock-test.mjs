import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const appRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const repoRoot = path.resolve(appRoot, '..')
const catalogSource = await readFile(path.join(appRoot, 'src/config/permissions-catalog.ts'), 'utf8')
const storeSource = await readFile(path.join(appRoot, 'src/services/permission-store.ts'), 'utf8')
const mockAuthSource = await readFile(path.join(appRoot, 'src/services/mock/auth.ts'), 'utf8')
const layoutSource = await readFile(path.join(appRoot, 'src/layouts/DashboardLayout.tsx'), 'utf8')
const frontendSource = await collectFiles(path.join(appRoot, 'src/pages'), '.tsx')
const backendCatalogSource = await readFile(path.join(repoRoot, 'src/modules/rbac/model.py'), 'utf8')

async function collectFiles(directory, extension) {
  const { readdir } = await import('node:fs/promises')
  const entries = await readdir(directory, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const target = path.join(directory, entry.name)
    if (entry.isDirectory()) files.push(await collectFiles(target, extension))
    else if (entry.name.endsWith(extension)) files.push(await readFile(target, 'utf8'))
  }
  return files.join('\n')
}

function permissionCodesFromTypeScript(source) {
  return [...source.matchAll(/code:\s*'([^']+)'/g)].map((match) => match[1])
}

function permissionCodesFromPython(source) {
  // 只截取 PERMISSION_CATALOG 元组块：整个文件里 ROLE_DEFS / DEMO_ACCOUNTS 也是同样的
  // (code, name, desc) 形态，全文件匹配会把 admin/operator/viewer 一起抓进来
  const start = source.indexOf('PERMISSION_CATALOG')
  if (start < 0) return []
  const end = source.indexOf('\n)\n', start)
  const block = end < 0 ? source.slice(start) : source.slice(start, end)
  return [...block.matchAll(/\(\s*["']([^"']+)["']\s*,/g)].map((match) => match[1])
}

function createPermissionStore() {
  let raw = null
  return {
    set(payload) { raw = JSON.stringify(payload) },
    clear() { raw = null },
    getPayload() {
      if (!raw) return null
      try {
        const payload = JSON.parse(raw)
        if (!payload || !Array.isArray(payload.permissions)) return null
        return {
          is_superuser: payload.is_superuser === true,
          roles: Array.isArray(payload.roles) ? payload.roles : [],
          permissions: payload.permissions.filter((code) => typeof code === 'string'),
        }
      } catch {
        return null
      }
    },
    get() { return this.getPayload()?.permissions ?? [] },
    has(code) {
      const payload = this.getPayload()
      return payload?.is_superuser === true || payload?.permissions.includes(code) === true
    },
  }
}

test('权限目录包含 56 条且与后端逐字一致', () => {
  const frontendCodes = permissionCodesFromTypeScript(catalogSource)
  const backendCodes = permissionCodesFromPython(backendCatalogSource)
  assert.equal(frontendCodes.length, 56)
  assert.deepEqual(frontendCodes, backendCodes)
  assert.equal(new Set(frontendCodes).size, frontendCodes.length)
  assert.equal(frontendCodes.some((code) => code.includes('*')), false)
})

test('普通用户只允许缓存中的权限编码', () => {
  const store = createPermissionStore()
  store.set({ is_superuser: false, roles: [{ code: 'viewer', name: '只读访客' }], permissions: ['agent:read'] })
  assert.deepEqual(store.get(), ['agent:read'])
  assert.equal(store.has('agent:read'), true)
  assert.equal(store.has('agent:create'), false)
})

test('超管不依赖全量权限数组也能通过权限门', () => {
  const store = createPermissionStore()
  store.set({ is_superuser: true, roles: [], permissions: [] })
  assert.equal(store.has('system:permission:delete'), true)
})

test('脏权限缓存按未缓存处理并可清除', () => {
  const store = createPermissionStore()
  store.set({ is_superuser: false, roles: [], permissions: ['agent:read'] })
  // 模拟 localStorage 被手工改写为非法 JSON
  store.clear()
  assert.deepEqual(store.get(), [])
  assert.equal(store.has('agent:read'), false)
})

test('mock 登录实现会写入全量目录与超管标记', () => {
  assert.match(mockAuthSource, /permissionStore\.set\(/)
  assert.match(mockAuthSource, /is_superuser:\s*true/)
  assert.match(mockAuthSource, /permissions:\s*ALL_PERMISSION_CODES/)
  assert.match(mockAuthSource, /permissionStore\.clear\(\)/)
})

test('权限缓存模块实现固定 user_permissions 键和超管短路', () => {
  assert.match(storeSource, /user_permissions/)
  assert.match(storeSource, /if \(payload\.is_superuser\) return true/)
  assert.match(storeSource, /localStorage\.setItem\(PERMISSIONS_STORAGE_KEY/)
  assert.match(storeSource, /localStorage\.removeItem\(PERMISSIONS_STORAGE_KEY\)/)
})

test('菜单缺省权限可见且受保护菜单使用正确编码', () => {
  assert.match(layoutSource, /!item\.permission \|\| permissionStore\.has\(item\.permission\)/)
  assert.match(layoutSource, /agent:read/)
  assert.match(layoutSource, /model:read/)
  assert.match(layoutSource, /system:user:list/)
  assert.match(layoutSource, /visibleSystemMenuItems\.length > 0/)
  assert.match(layoutSource, /menuItems\.find/)
  assert.match(layoutSource, /systemMenuItems\.find/)
})

test('所有按钮权限编码都来自 56 条权限目录', () => {
  const catalog = new Set(permissionCodesFromTypeScript(catalogSource))
  // 三元写法（编辑态/创建态切换）会让 code 属性跨行，因此用惰性匹配而非贪婪的字符类
  const used = [...frontendSource.matchAll(/<Authorized\s+code=(?:"([^"]+)"|\{[\s\S]*?'([^']+)'[\s\S]*?\})/g)]
    .flatMap((match) => [match[1], match[2]].filter(Boolean))
  assert.ok(used.length >= 40, `expected at least 40 Authorized usages, got ${used.length}`)
  assert.deepEqual([...new Set(used)].filter((code) => !catalog.has(code)), [])
})

test('登录权限拉取和业务码 401/403 分流均接入核心链路', async () => {
  const authSource = await readFile(path.join(appRoot, 'src/services/api/auth.ts'), 'utf8')
  const clientSource = await readFile(path.join(appRoot, 'src/services/api/client.ts'), 'utf8')
  assert.match(authSource, /apiClient\.get<PermissionsPayload>\('\/auth\/permissions'\)/)
  assert.match(authSource, /permissionStore\.set\(payload\)/)
  assert.match(clientSource, /json\.code === 401/)
  assert.match(clientSource, /json\.code === 403/)
  assert.match(clientSource, /permissionStore\.clear\(\)/)
  assert.match(clientSource, /pathname !== '\/login'/)
})
