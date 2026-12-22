// 权限缓存模块（PRD §6.1：登录后拉取一次，localStorage 缓存，页面刷新不重取）
// localStorage 键固定为 user_permissions；超管 payload.is_superuser=true 时 has() 恒 true

export interface RoleBrief {
  code: string
  name: string
}

export interface PermissionsPayload {
  is_superuser: boolean
  roles: RoleBrief[]
  permissions: string[]
}

const PERMISSIONS_STORAGE_KEY = 'user_permissions'

// 解析结果按"原始字符串"记忆化：同一份缓存只 JSON.parse 一次，
// 53 个按钮门在同一轮渲染里反复 has() 不再重复解析（localStorage 被改写时自动失效）。
// 注意：get()/getPayload() 返回的是缓存对象本体，调用方按只读使用，不要就地修改。
let cachedRaw: string | null = null
let cachedPayload: PermissionsPayload | null = null

function readPayload(): PermissionsPayload | null {
  const raw = localStorage.getItem(PERMISSIONS_STORAGE_KEY)
  if (raw === cachedRaw) return cachedPayload
  cachedRaw = raw
  cachedPayload = null
  if (!raw) return null
  try {
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null) {
      localStorage.removeItem(PERMISSIONS_STORAGE_KEY)
      cachedRaw = null
      return null
    }
    const obj = parsed as Partial<PermissionsPayload>
    if (!Array.isArray(obj.permissions)) {
      localStorage.removeItem(PERMISSIONS_STORAGE_KEY)
      cachedRaw = null
      return null
    }
    cachedPayload = {
      is_superuser: obj.is_superuser === true,
      roles: Array.isArray(obj.roles)
        ? obj.roles.filter((r): r is RoleBrief => typeof r === 'object' && r !== null && typeof (r as RoleBrief).code === 'string')
        : [],
      permissions: obj.permissions.filter((c): c is string => typeof c === 'string'),
    }
    return cachedPayload
  } catch {
    // 脏数据 / 被手工改过：按未缓存处理，让 ensurePermissionsLoaded() 补拉
    localStorage.removeItem(PERMISSIONS_STORAGE_KEY)
    cachedRaw = null
    return null
  }
}

export const permissionStore = {
  set(payload: PermissionsPayload): void {
    localStorage.setItem(PERMISSIONS_STORAGE_KEY, JSON.stringify(payload))
  },

  get(): string[] {
    return readPayload()?.permissions ?? []
  },

  getPayload(): PermissionsPayload | null {
    return readPayload()
  },

  has(code: string): boolean {
    const payload = readPayload()
    if (!payload) return false
    if (payload.is_superuser) return true
    return payload.permissions.includes(code)
  },

  isSuperuser(): boolean {
    return readPayload()?.is_superuser === true
  },

  clear(): void {
    localStorage.removeItem(PERMISSIONS_STORAGE_KEY)
    // 显式清掉记忆化状态，保持 cachedRaw === null ⟺ cachedPayload === null
    cachedRaw = null
    cachedPayload = null
  },
}
