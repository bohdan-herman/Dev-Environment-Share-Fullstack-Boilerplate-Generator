import { createContext } from 'react'

import type { LoginData, RegisterData, User } from '../../api/auth'

/**
 * loading       – při startu aplikace se ověřuje, zda je uživatel přihlášený,
 * authenticated – přihlášený uživatel je v `user`,
 * anonymous     – nikdo není přihlášený.
 */
export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

export interface AuthContextValue {
  status: AuthStatus
  user: User | null
  login: (data: LoginData) => Promise<void>
  register: (data: RegisterData) => Promise<void>
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)
