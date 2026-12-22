import { USE_MOCK } from './config'
import { apiClient, tokenStorage } from './api/client'
import { permissionStore } from './permission-store'
import type { PermissionsPayload } from './permission-store'
import { mockPermissionService } from './mock/permission'

// 走 apiClient（而非 auth.ts 内私有的 rawGet），以复用 Authorization 头与业务码 401 处理
const apiPermissionService = {
  async fetchMyPermissions(): Promise<PermissionsPayload> {
    return apiClient.get<PermissionsPayload>('/auth/permissions')
  },
}

export const permissionService = USE_MOCK ? mockPermissionService : apiPermissionService

// 已登录但权限缓存缺失（老 token 残留 / 登录时拉取失败）时补拉一次。
// 页面刷新不重取（PRD §6.1）；并发调用共享同一次拉取，不重复请求。
let pending: Promise<void> | null = null

export function ensurePermissionsLoaded(): Promise<void> {
  if (permissionStore.getPayload() !== null) return Promise.resolve() // 缓存命中（含"零权限用户"）
  if (pending) return pending
  pending = (async () => {
    try {
      const service = USE_MOCK ? mockPermissionService : apiPermissionService
      if (!USE_MOCK && !tokenStorage.isValid()) return // 未登录/过期：交给 AuthGuard 与 apiClient 兜底
      permissionStore.set(await service.fetchMyPermissions())
    } finally {
      pending = null
    }
  })()
  return pending
}
