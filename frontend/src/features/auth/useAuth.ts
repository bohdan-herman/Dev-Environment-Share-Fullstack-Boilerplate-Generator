import { useContext } from 'react'

import { AuthContext, type AuthContextValue } from './authContext'

/** Přístup k přihlášenému uživateli. Použitelné jen uvnitř <AuthProvider>. */
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth() lze použít jen uvnitř <AuthProvider>.')
  return context
}
