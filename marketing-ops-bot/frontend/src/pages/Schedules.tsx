import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Bot, RunMode, Schedule, Task } from '../api/types'

const SLOT_PRESETS: { slots: number; label: string }[] = [
  { slots: 1, label: 'Every 30 minutes' },
  { slots: 2, label: 'Every hour' },
  { slots: 4, label: 'Every 2 hours' },
  { slots: 12, label: 'Every 6 hours' },
  { slots: 24, label: 'Every 12 hours' },
  { slots: 48, label: 'Daily' },
  { slots: 336, label: 'Weekly' },
]

function formatSlots(n: number): string {
  const preset = SLOT_PRESETS.find((p) => p.slots === n)
  if (preset) return preset.label
  const minutes = n * 30
  if (minutes % 60 === 0) return `Every ${minutes / 60} hour(s)`
  return `Every ${minutes} minutes`
}

function fromLocalInput(local: string): string | null {
  if (!local) return null
  const d = new Date(local)
  if (Number.isNaN(d.getTime())) return null
  return d.toISOString()
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

function Field({
  label,
  children,
  className = '',
}: {
  label: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <label className={`field ${className}`.trim()}>
      <span className="field-label">{label}</span>
      {children}
    </label>
  )
}

function ModeToggle({
  value,
  onChange,
}: {
  value: RunMode
  onChange: (mode: RunMode) => void
}) {
  return (
    <div className="segmented" role="group" aria-label="Mode">
      <button
        type="button"
        className={value === 'test' ? 'active' : ''}
        onClick={() => onChange('test')}
      >
        Test
      </button>
      <button
        type="button"
        className={value === 'live' ? 'active' : ''}
        onClick={() => onChange('live')}
      >
        Live
      </button>
    </div>
  )
}

export function SchedulesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [schedules, setSchedules] = useState<Schedule[]>([])
  const [bots, setBots] = useState<Bot[]>([])
  const [tasksByBot, setTasksByBot] = useState<Record<string, Task[]>>({})
  const [error, setError] = useState<string | null>(null)
  const [filterBot, setFilterBot] = useState(searchParams.get('bot') ?? '')
  const [showDisabled, setShowDisabled] = useState(true)

  const [botId, setBotId] = useState('')
  const [taskId, setTaskId] = useState('')
  const [everyNSlots, setEveryNSlots] = useState(2)
  const [mode, setMode] = useState<RunMode>('test')
  const [label, setLabel] = useState('')
  const [nextRunLocal, setNextRunLocal] = useState('')
  const [busy, setBusy] = useState(false)

  const botMap = useMemo(() => Object.fromEntries(bots.map((b) => [b.id, b])), [bots])
  const taskMap = useMemo(() => {
    const map: Record<string, Task> = {}
    for (const list of Object.values(tasksByBot)) {
      for (const t of list) map[t.id] = t
    }
    return map
  }, [tasksByBot])

  async function loadTasksForBot(id: string) {
    if (!id || tasksByBot[id]) return
    const tasks = await api.listTasks(id)
    setTasksByBot((prev) => ({ ...prev, [id]: tasks }))
  }

  async function load() {
    try {
      const [schedList, botList] = await Promise.all([api.listSchedules(), api.listBots()])
      setSchedules(schedList)
      setBots(botList)
      const preferred = searchParams.get('bot')
      if (preferred && botList.some((b) => b.id === preferred)) {
        setBotId(preferred)
        setFilterBot(preferred)
      } else if (!botId && botList[0]) {
        setBotId(botList[0].id)
      }
      const botIds = new Set(schedList.map((s) => s.bot_id))
      if (botList[0]) botIds.add(botList[0].id)
      await Promise.all(
        [...botIds].map(async (id) => {
          const tasks = await api.listTasks(id)
          setTasksByBot((prev) => ({ ...prev, [id]: tasks }))
        }),
      )
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load schedules')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  useEffect(() => {
    if (!botId) return
    void (async () => {
      try {
        await loadTasksForBot(botId)
        const tasks = await api.listTasks(botId)
        setTasksByBot((prev) => ({ ...prev, [botId]: tasks }))
        setTaskId((current) => {
          if (current && tasks.some((t) => t.id === current)) return current
          return tasks[0]?.id ?? ''
        })
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load tasks')
      }
    })()
  }, [botId])

  const visible = schedules.filter((s) => {
    if (filterBot && s.bot_id !== filterBot) return false
    if (!showDisabled && !s.enabled) return false
    return true
  })

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    if (!botId || !taskId) {
      setError('Pick a bot and task')
      return
    }
    setBusy(true)
    try {
      await api.createSchedule({
        bot_id: botId,
        task_id: taskId,
        every_n_slots: everyNSlots,
        mode,
        label,
        enabled: true,
        next_run_at: fromLocalInput(nextRunLocal),
      })
      setLabel('')
      setNextRunLocal('')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Create failed')
    } finally {
      setBusy(false)
    }
  }

  async function toggleEnabled(sched: Schedule) {
    try {
      await api.updateSchedule(sched.id, { enabled: !sched.enabled })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  async function changeInterval(sched: Schedule, slots: number) {
    try {
      await api.updateSchedule(sched.id, { every_n_slots: slots })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  async function setSchedMode(sched: Schedule, next: RunMode) {
    try {
      await api.updateSchedule(sched.id, { mode: next })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  async function runNextNow(sched: Schedule) {
    try {
      await api.updateSchedule(sched.id, { next_run_at: new Date().toISOString() })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  async function remove(sched: Schedule) {
    if (!confirm('Delete this schedule?')) return
    try {
      await api.deleteSchedule(sched.id)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  const createTasks = tasksByBot[botId] ?? []

  return (
    <section className="page">
      <header className="page-header">
        <div>
          <h1>Schedules</h1>
          <p className="lede">
            30-minute slots. External cron hits the tick endpoint; due rows here are what actually run.
          </p>
        </div>
        <button type="button" className="btn ghost" onClick={() => void load()}>
          Refresh
        </button>
      </header>

      {error && <p className="error">{error}</p>}

      <form className="schedule-create" onSubmit={onCreate}>
        <div className="schedule-create-head">
          <h2>Add schedule</h2>
          <p className="muted">Leave next run empty to make it due on the next tick.</p>
        </div>

        <div className="schedule-grid">
          <Field label="Bot">
            <div className="select-wrap">
              <select className="field-control" value={botId} onChange={(e) => setBotId(e.target.value)} required>
                {bots.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
          </Field>

          <Field label="Task">
            <div className="select-wrap">
              <select
                className="field-control"
                value={taskId}
                onChange={(e) => setTaskId(e.target.value)}
                required
              >
                {createTasks.length === 0 && <option value="">No tasks on this bot</option>}
                {createTasks.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.task_type_key}
                  </option>
                ))}
              </select>
            </div>
          </Field>

          <Field label="Interval">
            <div className="select-wrap">
              <select
                className="field-control"
                value={everyNSlots}
                onChange={(e) => setEveryNSlots(Number(e.target.value))}
              >
                {SLOT_PRESETS.map((p) => (
                  <option key={p.slots} value={p.slots}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
          </Field>

          <Field label="Mode">
            <ModeToggle value={mode} onChange={setMode} />
          </Field>

          <Field label="Label">
            <input
              className="field-control"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Optional note"
            />
          </Field>

          <Field label="Next run">
            <input
              className="field-control"
              type="datetime-local"
              value={nextRunLocal}
              onChange={(e) => setNextRunLocal(e.target.value)}
            />
          </Field>
        </div>

        <div className="schedule-create-actions">
          <button className="btn primary" type="submit" disabled={busy || !taskId}>
            {busy ? 'Saving…' : 'Create schedule'}
          </button>
        </div>
      </form>

      <div className="schedule-toolbar">
        <Field label="Filter by bot" className="toolbar-field">
          <div className="select-wrap">
            <select
              className="field-control"
              value={filterBot}
              onChange={(e) => {
                const value = e.target.value
                setFilterBot(value)
                if (value) setSearchParams({ bot: value })
                else setSearchParams({})
              }}
            >
              <option value="">All bots</option>
              {bots.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        </Field>
        <label className="toggle-check">
          <input
            type="checkbox"
            checked={showDisabled}
            onChange={(e) => setShowDisabled(e.target.checked)}
          />
          <span>Show paused</span>
        </label>
      </div>

      <ul className="schedule-list">
        {visible.map((sched) => {
          const bot = botMap[sched.bot_id]
          const task = taskMap[sched.task_id]
          const due =
            sched.enabled &&
            sched.next_run_at &&
            new Date(sched.next_run_at).getTime() <= Date.now()
          const intervalValue = SLOT_PRESETS.some((p) => p.slots === sched.every_n_slots)
            ? sched.every_n_slots
            : ''

          return (
            <li key={sched.id} className="schedule-row">
              <div className="schedule-main">
                <div className="schedule-title-row">
                  <span className={`pill ${sched.enabled ? 'on' : 'off'}`}>
                    {sched.enabled ? 'Enabled' : 'Paused'}
                  </span>
                  <span className={`pill soft mode-${sched.mode}`}>{sched.mode}</span>
                  {due && <span className="pill due">Due</span>}
                  {sched.label && <span className="schedule-label">{sched.label}</span>}
                </div>
                <p className="bot-name">
                  <Link to={`/bots/${sched.bot_id}`}>{bot?.name ?? sched.bot_id}</Link>
                  <span className="muted"> · </span>
                  <span>{task?.task_type_key ?? sched.task_id}</span>
                </p>
                <dl className="schedule-meta">
                  <div>
                    <dt>Cadence</dt>
                    <dd>{formatSlots(sched.every_n_slots)}</dd>
                  </div>
                  <div>
                    <dt>Next</dt>
                    <dd>{formatWhen(sched.next_run_at)}</dd>
                  </div>
                  <div>
                    <dt>Last</dt>
                    <dd>{formatWhen(sched.last_run_at)}</dd>
                  </div>
                </dl>
              </div>

              <div className="schedule-controls">
                <Field label="Interval">
                  <div className="select-wrap">
                    <select
                      className="field-control compact"
                      aria-label="Interval"
                      value={intervalValue}
                      onChange={(e) => {
                        const v = Number(e.target.value)
                        if (v) void changeInterval(sched, v)
                      }}
                    >
                      {intervalValue === '' && (
                        <option value="">{formatSlots(sched.every_n_slots)}</option>
                      )}
                      {SLOT_PRESETS.map((p) => (
                        <option key={p.slots} value={p.slots}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </Field>
                <Field label="Mode">
                  <ModeToggle value={sched.mode} onChange={(m) => void setSchedMode(sched, m)} />
                </Field>
                <div className="schedule-actions">
                  <button type="button" className="btn ghost" onClick={() => void toggleEnabled(sched)}>
                    {sched.enabled ? 'Pause' : 'Enable'}
                  </button>
                  <button type="button" className="btn ghost" onClick={() => void runNextNow(sched)}>
                    Due now
                  </button>
                  <button type="button" className="btn ghost danger" onClick={() => void remove(sched)}>
                    Delete
                  </button>
                </div>
              </div>
            </li>
          )
        })}
        {visible.length === 0 && (
          <li className="empty">No schedules yet — add one above after you have bots with tasks.</li>
        )}
      </ul>
    </section>
  )
}
