import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Bot, RunMode, Task } from '../api/types'

export function BotDetailPage() {
  const { botId = '' } = useParams()
  const navigate = useNavigate()
  const [bot, setBot] = useState<Bot | null>(null)
  const [tasks, setTasks] = useState<Task[]>([])
  const [error, setError] = useState<string | null>(null)
  const [runNote, setRunNote] = useState<string | null>(null)
  const [accountsJson, setAccountsJson] = useState('{}')
  const [savingAccounts, setSavingAccounts] = useState(false)

  async function load() {
    try {
      const [b, t] = await Promise.all([api.getBot(botId), api.listTasks(botId)])
      setBot(b)
      setTasks(t)
      setAccountsJson(JSON.stringify(b.platform_accounts ?? {}, null, 2))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load bot')
    }
  }

  useEffect(() => {
    void load()
  }, [botId])

  async function toggleBot() {
    if (!bot) return
    await api.updateBot(bot.id, { active: !bot.active })
    await load()
  }

  async function toggleTask(task: Task) {
    await api.updateTask(task.id, { enabled: !task.enabled })
    await load()
  }

  async function removeTask(task: Task) {
    if (!confirm(`Delete task ${task.task_type_key}?`)) return
    await api.deleteTask(task.id)
    await load()
  }

  async function removeBot() {
    if (!bot || !confirm(`Delete bot “${bot.name}” and its tasks?`)) return
    await api.deleteBot(bot.id)
    navigate('/')
  }

  async function runNow(mode: RunMode) {
    setRunNote(null)
    try {
      const runs = await api.runBot(botId, mode)
      setRunNote(`Ran ${runs.length} task(s) in ${mode} mode — ${runs.map((r) => r.status).join(', ')}`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Run failed')
    }
  }

  async function saveAccounts() {
    setSavingAccounts(true)
    try {
      const parsed = JSON.parse(accountsJson) as Record<string, Record<string, unknown>>
      await api.updateBot(botId, { platform_accounts: parsed })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid platform_accounts JSON')
    } finally {
      setSavingAccounts(false)
    }
  }

  if (!bot && !error) return <p className="muted">Loading…</p>
  if (!bot) return <p className="error">{error}</p>

  return (
    <section className="page">
      <header className="page-header">
        <div>
          <Link to="/" className="back">
            ← Bots
          </Link>
          <h1>{bot.name}</h1>
          <p className="lede">{bot.description || 'Configure tasks and run on demand.'}</p>
        </div>
        <div className="header-actions">
          <span className={`pill ${bot.active ? 'on' : 'off'}`}>{bot.active ? 'Active' : 'Paused'}</span>
          <button type="button" className="btn ghost" onClick={() => void toggleBot()}>
            {bot.active ? 'Pause bot' : 'Activate bot'}
          </button>
          <button type="button" className="btn" onClick={() => void runNow('test')}>
            Run test
          </button>
          <button type="button" className="btn primary" onClick={() => void runNow('live')}>
            Run live
          </button>
          <Link className="btn ghost" to={`/schedules?bot=${bot.id}`}>
            Schedules
          </Link>
        </div>
      </header>

      {error && <p className="error">{error}</p>}
      {runNote && <p className="notice">{runNote}</p>}

      <div className="split">
        <div>
          <div className="section-head">
            <h2>Tasks</h2>
            <Link className="btn primary" to={`/bots/${bot.id}/tasks/new`}>
              Add task
            </Link>
          </div>
          <ul className="task-list">
            {tasks.map((task) => (
              <li key={task.id} className="task-row">
                <div>
                  <Link to={`/bots/${bot.id}/tasks/${task.id}`} className="bot-name">
                    {task.task_type_key}
                  </Link>
                  <p className="muted">
                    schedule <code>{task.schedule}</code>
                  </p>
                </div>
                <div className="bot-meta">
                  <span className={`pill ${task.enabled ? 'on' : 'off'}`}>
                    {task.enabled ? 'Enabled' : 'Disabled'}
                  </span>
                  <button type="button" className="btn ghost" onClick={() => void toggleTask(task)}>
                    {task.enabled ? 'Disable' : 'Enable'}
                  </button>
                  <button type="button" className="btn ghost danger" onClick={() => void removeTask(task)}>
                    Delete
                  </button>
                </div>
              </li>
            ))}
            {tasks.length === 0 && <li className="empty">No tasks — add one from the registry.</li>}
          </ul>
        </div>

        <aside className="side-panel">
          <h2>Platform accounts</h2>
          <p className="muted">JSON map of platform → credential / account refs.</p>
          <textarea rows={12} value={accountsJson} onChange={(e) => setAccountsJson(e.target.value)} />
          <button type="button" className="btn" disabled={savingAccounts} onClick={() => void saveAccounts()}>
            Save accounts
          </button>
          <button type="button" className="btn ghost danger" onClick={() => void removeBot()}>
            Delete bot
          </button>
        </aside>
      </div>
    </section>
  )
}
