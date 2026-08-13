import type {
  ActionLogEntry,
  Bot,
  PlatformInfo,
  ProposedAction,
  Run,
  RunMode,
  Schedule,
  ScheduleCreate,
  ScheduleUpdate,
  Task,
  TaskType,
} from './types'

const CRED_KEY = 'mob_basic_auth'

export function getStoredCredentials(): { username: string; password: string } | null {
  const raw = sessionStorage.getItem(CRED_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as { username: string; password: string }
  } catch {
    return null
  }
}

export function setStoredCredentials(username: string, password: string) {
  sessionStorage.setItem(CRED_KEY, JSON.stringify({ username, password }))
}

export function clearStoredCredentials() {
  sessionStorage.removeItem(CRED_KEY)
}

function authHeader(): Record<string, string> {
  const creds = getStoredCredentials()
  if (!creds) return {}
  const token = btoa(`${creds.username}:${creds.password}`)
  return { Authorization: `Basic ${token}` }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...authHeader(),
    ...(init.headers as Record<string, string> | undefined),
  }
  if (init.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(path, { ...init, headers })
  if (res.status === 204) return undefined as T
  const text = await res.text()
  let body: unknown = null
  if (text) {
    try {
      body = JSON.parse(text)
    } catch {
      body = text
    }
  }
  if (!res.ok) {
    const detail =
      typeof body === 'object' && body && 'detail' in body
        ? String((body as { detail: unknown }).detail)
        : res.statusText
    throw new Error(detail || `HTTP ${res.status}`)
  }
  return body as T
}

export const api = {
  ping: () => request<{ message: string }>('/api/ping'),

  listBots: () => request<Bot[]>('/api/bots'),
  getBot: (id: string) => request<Bot>(`/api/bots/${id}`),
  createBot: (payload: Partial<Bot> & { name: string }) =>
    request<Bot>('/api/bots', { method: 'POST', body: JSON.stringify(payload) }),
  updateBot: (id: string, payload: Partial<Bot>) =>
    request<Bot>(`/api/bots/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteBot: (id: string) => request<void>(`/api/bots/${id}`, { method: 'DELETE' }),

  listTasks: (botId: string) => request<Task[]>(`/api/bots/${botId}/tasks`),
  createTask: (botId: string, payload: Partial<Task> & { task_type_key: string }) =>
    request<Task>(`/api/bots/${botId}/tasks`, { method: 'POST', body: JSON.stringify(payload) }),
  updateTask: (id: string, payload: Partial<Task>) =>
    request<Task>(`/api/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTask: (id: string) => request<void>(`/api/tasks/${id}`, { method: 'DELETE' }),

  listTaskTypes: () => request<TaskType[]>('/api/task-types'),
  listPlatforms: () => request<PlatformInfo[]>('/api/platforms'),

  runBot: (botId: string, mode: RunMode) =>
    request<Run[]>(`/api/bots/${botId}/run`, { method: 'POST', body: JSON.stringify({ mode }) }),
  listRuns: (botId?: string, date?: string) => {
    const q = new URLSearchParams()
    if (botId) q.set('bot_id', botId)
    if (date) q.set('date', date)
    const suffix = q.toString() ? `?${q}` : ''
    return request<Run[]>(`/api/runs${suffix}`)
  },
  actionLog: (botId: string, date?: string) => {
    const q = new URLSearchParams({ bot_id: botId })
    if (date) q.set('date', date)
    return request<ActionLogEntry[]>(`/api/action-log?${q}`)
  },

  listProposedActions: (status = 'pending') =>
    request<ProposedAction[]>(`/api/proposed-actions?status=${encodeURIComponent(status)}`),
  approveAction: (id: string, reviewed_by = 'admin') =>
    request<ProposedAction>(`/api/proposed-actions/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewed_by }),
    }),
  rejectAction: (id: string, reviewed_by = 'admin') =>
    request<ProposedAction>(`/api/proposed-actions/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reviewed_by }),
    }),

  listSchedules: (botId?: string, enabled?: boolean) => {
    const q = new URLSearchParams()
    if (botId) q.set('bot_id', botId)
    if (enabled !== undefined) q.set('enabled', String(enabled))
    const suffix = q.toString() ? `?${q}` : ''
    return request<Schedule[]>(`/api/schedules${suffix}`)
  },
  createSchedule: (payload: ScheduleCreate) =>
    request<Schedule>('/api/schedules', { method: 'POST', body: JSON.stringify(payload) }),
  updateSchedule: (id: string, payload: ScheduleUpdate) =>
    request<Schedule>(`/api/schedules/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteSchedule: (id: string) => request<void>(`/api/schedules/${id}`, { method: 'DELETE' }),
}
