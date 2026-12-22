import { ALL_PERMISSION_CODES } from '@/config/permissions-catalog'
import type { PermissionsPayload } from '../permission-store'

// Mock 模式：权限恒为全部 56 条（PRD §6.3：mock 行为与 V1 一致）
export const mockPermissionService = {
  async fetchMyPermissions(): Promise<PermissionsPayload> {
    await new Promise((r) => setTimeout(r, 200))
    return {
      is_superuser: true,
      roles: [{ code: 'admin', name: '管理员' }],
      permissions: ALL_PERMISSION_CODES,
    }
  },
}
