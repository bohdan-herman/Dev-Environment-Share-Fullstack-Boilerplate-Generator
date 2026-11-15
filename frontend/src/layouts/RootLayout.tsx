import { Outlet } from 'react-router'

import { AuthProvider } from '../features/auth/AuthProvider'

/** Kořen aplikace – informace o přihlášení jsou dostupné na všech stránkách. */
export function RootLayout() {
  return (
    <AuthProvider>
      <Outlet />
    </AuthProvider>
  )
}
