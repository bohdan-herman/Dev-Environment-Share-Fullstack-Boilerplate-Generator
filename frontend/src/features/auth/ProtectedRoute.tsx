import { Navigate, Outlet, useLocation } from 'react-router'

import { useAuth } from './useAuth'

/**
 * Chrání stránky jen pro přihlášené. Nepřihlášeného uživatele přesměruje na /login
 * a zapamatuje si, kam chtěl jít (po přihlášení se tam vrátí).
 */
export function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return (
      <p role="status" className="p-8 text-center text-slate-500">
        Načítání…
      </p>
    )
  }

  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <Outlet />
}
