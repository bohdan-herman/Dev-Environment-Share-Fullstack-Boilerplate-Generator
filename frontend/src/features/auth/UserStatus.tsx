import { Link } from 'react-router'

import { useAuth } from './useAuth'

/** Přihlášený uživatel s tlačítkem Odhlásit, nebo odkazy na přihlášení a registraci. */
export function UserStatus() {
  const { status, user, logout } = useAuth()

  if (status === 'loading') return null

  if (status === 'authenticated' && user) {
    return (
      <div className="flex items-center gap-3 text-sm">
        <span>
          Přihlášen jako <strong>{user.username}</strong>
        </span>
        <Link to="/projects" className="font-medium text-blue-600 hover:underline">
          Moje projekty
        </Link>
        <button
          type="button"
          onClick={() => logout()}
          className="rounded-lg border border-slate-300 px-3 py-1 hover:bg-slate-50"
        >
          Odhlásit
        </button>
      </div>
    )
  }

  return (
    <nav className="flex items-center gap-3 text-sm">
      <Link to="/login" className="font-medium text-blue-600 hover:underline">
        Přihlásit se
      </Link>
      <Link
        to="/register"
        className="rounded-lg bg-blue-600 px-3 py-1 font-medium text-white hover:bg-blue-700"
      >
        Registrace
      </Link>
    </nav>
  )
}
