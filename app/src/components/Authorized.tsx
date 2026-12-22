import type { ReactNode } from 'react'
import { usePermission } from '@/hooks/usePermission'

// 按钮级权限门：无权限 → 不渲染（return null），不做禁用态、不改样式（PRD §6.3）
export function Authorized({ code, children }: { code: string; children: ReactNode }) {
  const allowed = usePermission(code)
  if (!allowed) return null
  return <>{children}</>
}

export default Authorized
