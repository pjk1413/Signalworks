import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  api,
  clearStoredCredentials,
  getStoredCredentials,
  setStoredCredentials,
} from '../api/client'

type AuthState = {
  username: string | null
  ready: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const existing = getStoredCredentials()
  const [username, setUsername] = useState<string | null>(existing?.username ?? null)
  const [ready] = useState(true)

  const login = useCallback(async (user: string, password: string) => {
    setStoredCredentials(user, password)
    try {
      await api.ping()
      setUsername(user)
    } catch (err) {
      clearStoredCredentials()
      setUsername(null)
      throw err
    }
  }, [])

  const logout = useCallback(() => {
    clearStoredCredentials()
    setUsername(null)
  }, [])

  const value = useMemo(
    () => ({ username, ready, login, logout }),
    [username, ready, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth requires AuthProvider')
  return ctx
}
