export type RunMode = 'live' | 'test'
export type ActionStatus = 'pending' | 'approved' | 'rejected' | 'executed' | 'simulated'

export interface Bot {
  id: string
  name: string
  description: string
  platform_accounts: Record<string, Record<string, unknown>>
  active: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface Task {
  id: string
  bot_id: string
  task_type_key: string
  params: Record<string, unknown>
  schedule: string
  enabled: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface TaskType {
  key: string
  name: string
  description: string
  platform: string
  params_schema: Record<string, unknown>
  kind: string
}

export interface Run {
  id: string
  bot_id: string
  task_id: string
  started_at?: string | null
  finished_at?: string | null
  mode: RunMode
  status: 'success' | 'error'
  summary: string
}

export interface ProposedAction {
  id: string
  run_id: string
  bot_id: string
  task_id: string
  platform: string
  action_type: string
  payload: Record<string, unknown>
  status: ActionStatus
  created_at?: string | null
  reviewed_by?: string | null
  reviewed_at?: string | null
  executed_at?: string | null
  result?: Record<string, unknown> | null
}

export interface ActionLogEntry {
  kind: 'run' | 'observation' | 'proposed_action'
  id: string
  bot_id: string
  task_id?: string
  run_id?: string
  timestamp?: string | null
  summary: string
  data: Record<string, unknown>
}

export interface PlatformInfo {
  key: string
  name: string
  status: string
}

export interface Schedule {
  id: string
  bot_id: string
  task_id: string
  every_n_slots: number
  mode: RunMode
  enabled: boolean
  label: string
  next_run_at?: string | null
  last_run_at?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export type ScheduleCreate = {
  bot_id: string
  task_id: string
  every_n_slots: number
  mode: RunMode
  enabled?: boolean
  label?: string
  next_run_at?: string | null
}

export type ScheduleUpdate = Partial<
  Pick<Schedule, 'every_n_slots' | 'mode' | 'enabled' | 'label' | 'next_run_at'>
>
