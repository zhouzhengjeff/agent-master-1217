import { API_BASE } from '../config'
import { permissionStore } from '../permission-store'

// Token 管理
export const tokenStorage = {
  get: () => localStorage.getItem('access_token'),
  set: (token: string) => localStorage.setItem('access_token', token),
  remove: () => localStorage.removeItem('access_token'),
  // JWT 解码 payload 的 exp 与当前时间比较；mock token（无 '.' 分段）恒有效；解析失败返回 false
  isValid(): boolean {
    const token = this.get()
    if (!token) return false
    const parts = token.split('.')
    if (parts.length < 3) return true
    try {
      const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
      const padding = b64.length % 4 === 0 ? '' : '='.repeat(4 - (b64.length % 4))
      const payload = JSON.parse(atob(b64 + padding)) as { exp?: number }
      return typeof payload.exp === 'number' && payload.exp * 1000 > Date.now()
    } catch {
      return false
    }
  },
}

class ApiClient {
  private baseUrl: string

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl
  }

  private getHeaders(): Record<string, string> {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    const token = tokenStorage.get()
    if (token) headers['Authorization'] = `Bearer ${token}`
    return headers
  }

  private async handleResponse<T>(res: Response): Promise<T> {
    if (res.status === 401) {
      tokenStorage.remove()
      permissionStore.clear()
      window.location.href = '/login'
      throw new Error('Unauthorized')
    }
    if (!res.ok) throw new Error(`API Error: ${res.status}`)
    const json = await res.json()
    // 业务码分流（后端 401/403 均为 HTTP 200 + 业务码）
    if (json.code === 401) {
      tokenStorage.remove()
      permissionStore.clear()
      if (window.location.pathname !== '/login') window.location.href = '/login'
      throw new Error(json.message || '未登录或 token 已过期')
    }
    if (json.code === 403) {
      // 停留本页提示，绝不跳转登录、不清 token
      throw new Error(json.message || '无权限执行该操作')
    }
    // 其余业务错误码
    if (json.code !== undefined && json.code !== 200 && json.code !== 0) {
      throw new Error(json.message || '请求失败')
    }
    return json.data !== undefined ? json.data : json
  }

  async get<T>(path: string, options?: { params?: Record<string, unknown> }): Promise<T> {
    const url = new URL(`${this.baseUrl}${path}`)
    if (options?.params) {
      Object.entries(options.params).forEach(([key, value]) => {
        if (value !== undefined && value !== null) {
          url.searchParams.set(key, String(value))
        }
      })
    }
    const res = await fetch(url.toString(), { headers: this.getHeaders() })
    return this.handleResponse<T>(res)
  }

  async post<T>(path: string, body?: unknown): Promise<T> {
    const isFormData = body instanceof FormData
    const headers = this.getHeaders()
    if (isFormData) delete headers['Content-Type'] // let browser set multipart boundary
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: 'POST',
      headers,
      body: isFormData ? body : body ? JSON.stringify(body) : undefined,
    })
    return this.handleResponse<T>(res)
  }

  async put<T>(path: string, body?: unknown): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: 'PUT',
      headers: this.getHeaders(),
      body: body ? JSON.stringify(body) : undefined,
    })
    return this.handleResponse<T>(res)
  }

  async delete<T>(path: string): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: 'DELETE',
      headers: this.getHeaders(),
    })
    return this.handleResponse<T>(res)
  }
}

export const apiClient = new ApiClient(API_BASE)
