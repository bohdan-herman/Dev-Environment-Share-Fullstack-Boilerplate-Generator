import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import * as authApi from '../../api/auth'
import { refreshAccessToken, setSessionExpiredHandler } from '../../api/client'
import { useToast } from '../toast/useToast'
import { AuthContext, type AuthContextValue, type AuthStatus } from './authContext'

/** Poskytuje celé aplikaci informaci o přihlášeném uživateli a akce login/register/logout. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<authApi.User | null>(null)
  const { showToast } = useToast()

  const setAnonymous = useCallback(() => {
    setUser(null)
    setStatus('anonymous')
  }, [])

  const loadCurrentUser = useCallback(async () => {
    const currentUser = await authApi.fetchCurrentUser()
    setUser(currentUser)
    setStatus('authenticated')
  }, [])

  // Při startu: platná refresh cookie = uživatel zůstává přihlášený i po obnovení stránky.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        if (await refreshAccessToken()) {
          if (cancelled) return
          const currentUser = await authApi.fetchCurrentUser()
          if (!cancelled) {
            setUser(currentUser)
            setStatus('authenticated')
          }
          return
        }
      } catch {
        // Uživatele se nepodařilo načíst – pokračuje jako nepřihlášený.
      }
      if (!cancelled) setAnonymous()
    })()
    return () => {
      cancelled = true
    }
  }, [setAnonymous])

  // Když přihlášení vyprší během práce (refresh selže), přepne se aplikace na nepřihlášeného.
  useEffect(() => {
    setSessionExpiredHandler(() => {
      setAnonymous()
      showToast('Přihlášení vypršelo. Přihlaste se prosím znovu.', 'info')
    })
    return () => setSessionExpiredHandler(null)
  }, [setAnonymous, showToast])

  const login = useCallback(
    async (data: authApi.LoginData) => {
      await authApi.login(data)
      await loadCurrentUser()
    },
    [loadCurrentUser],
  )

  const register = useCallback(
    async (data: authApi.RegisterData) => {
      await authApi.register(data)
      // Po registraci se uživatel rovnou přihlásí.
      await login({ email: data.email, password: data.password })
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // Odhlášení na serveru se nepovedlo (např. výpadek sítě) – lokálně se odhlásí i tak.
    }
    setAnonymous()
  }, [setAnonymous])

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, login, register, logout }),
    [status, user, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
