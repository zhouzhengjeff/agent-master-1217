import { permissionStore } from '@/services/permission-store'

// 权限只在登录/登出时变化（PRD N4），任何变化都伴随路由跳转，
// 因此无需订阅/状态，每次渲染即时读取即可。
export function usePermission(code: string): boolean {
  return permissionStore.has(code)
}
