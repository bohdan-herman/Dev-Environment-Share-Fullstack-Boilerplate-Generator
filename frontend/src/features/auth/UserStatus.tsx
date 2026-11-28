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
        <Link to="/projects" className="text-link font-medium hover:underline">
          Moje projekty
        </Link>
        <button
          type="button"
          onClick={() => logout()}
          className="border-border hover:bg-surface rounded-lg border px-3 py-1"
        >
          Odhlásit
        </button>
      </div>
    )
  }

  return (
    <nav className="flex items-center gap-3 text-sm">
      <Link to="/login" className="text-link font-medium hover:underline">
        Přihlásit se
      </Link>
      <Link
        to="/register"
        className="bg-primary text-on-primary hover:bg-primary-hover rounded-lg px-3 py-1 font-medium"
      >
        Registrace
      </Link>
    </nav>
  )
}
