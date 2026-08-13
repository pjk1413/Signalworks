import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Task, TaskType } from '../api/types'

function schemaDefaults(schema: Record<string, unknown> | undefined): Record<string, unknown> {
  const props = (schema?.properties ?? {}) as Record<string, { default?: unknown }>
  const out: Record<string, unknown> = {}
  for (const [key, def] of Object.entries(props)) {
    if (def && 'default' in def) out[key] = def.default
  }
  return out
}

export function TaskEditorPage() {
  const { botId = '', taskId } = useParams()
  const isNew = !taskId || taskId === 'new'
  const navigate = useNavigate()

  const [types, setTypes] = useState<TaskType[]>([])
  const [taskTypeKey, setTaskTypeKey] = useState('')
  const [schedule, setSchedule] = useState('0 */6 * * *')
  const [enabled, setEnabled] = useState(true)
  const [paramsText, setParamsText] = useState('{}')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const selected = useMemo(
    () => types.find((t) => t.key === taskTypeKey) ?? null,
    [types, taskTypeKey],
  )

  useEffect(() => {
    void (async () => {
      try {
        const list = await api.listTaskTypes()
        setTypes(list)
        if (isNew && list[0] && !taskTypeKey) {
          setTaskTypeKey(list[0].key)
          setParamsText(JSON.stringify(schemaDefaults(list[0].params_schema), null, 2))
        }
        if (!isNew && taskId) {
          const tasks = await api.listTasks(botId)
          const existing = tasks.find((t: Task) => t.id === taskId)
          if (!existing) {
            setError('Task not found')
            return
          }
          setTaskTypeKey(existing.task_type_key)
          setSchedule(existing.schedule)
          setEnabled(existing.enabled)
          setParamsText(JSON.stringify(existing.params ?? {}, null, 2))
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load')
      }
    })()
  }, [botId, taskId, isNew])

  function onTypeChange(key: string) {
    setTaskTypeKey(key)
    const tt = types.find((t) => t.key === key)
    if (tt && isNew) {
      setParamsText(JSON.stringify(schemaDefaults(tt.params_schema), null, 2))
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const params = JSON.parse(paramsText) as Record<string, unknown>
      if (isNew) {
        await api.createTask(botId, {
          task_type_key: taskTypeKey,
          schedule,
          enabled,
          params,
        })
      } else if (taskId) {
        await api.updateTask(taskId, {
          task_type_key: taskTypeKey,
          schedule,
          enabled,
          params,
        })
      }
      navigate(`/bots/${botId}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="page narrow">
      <header className="page-header">
        <div>
          <Link to={`/bots/${botId}`} className="back">
            ← Bot
          </Link>
          <h1>{isNew ? 'Add task' : 'Edit task'}</h1>
          <p className="lede">Pick a capability from the registry and configure its params.</p>
        </div>
      </header>

      {error && <p className="error">{error}</p>}

      <form className="stack editor" onSubmit={onSubmit}>
        <label>
          Task type
          <select value={taskTypeKey} onChange={(e) => onTypeChange(e.target.value)} required>
            {types.map((t) => (
              <option key={t.key} value={t.key}>
                {t.name} ({t.key})
              </option>
            ))}
          </select>
        </label>

        {selected && (
          <div className="hint-block">
            <p>{selected.description}</p>
            <p className="muted">
              Platform <strong>{selected.platform}</strong> · kind <strong>{selected.kind}</strong>
            </p>
          </div>
        )}

        <label>
          Schedule (cron)
          <input value={schedule} onChange={(e) => setSchedule(e.target.value)} required />
        </label>

        <label className="check">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          Enabled
        </label>

        <label>
          Params (JSON)
          <textarea rows={12} value={paramsText} onChange={(e) => setParamsText(e.target.value)} />
        </label>

        <div className="header-actions">
          <button className="btn primary" type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Save task'}
          </button>
          <Link className="btn ghost" to={`/bots/${botId}`}>
            Cancel
          </Link>
        </div>
      </form>
    </section>
  )
}
