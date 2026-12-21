import { Link, useNavigate } from 'react-router'

import { Button } from '../../components/ui/Button'
import { buttonClasses } from '../../components/ui/buttonStyles'
import { cn } from '../../lib/cn'
import { useToast } from '../toast/useToast'
import { useAuth } from './useAuth'

interface UserStatusProps {
  /** Volá se po kliknutí na odkaz nebo odhlášení (např. zavře mobilní menu). */
  onAction?: () => void
  /** Roztáhnout na celou šířku (mobilní menu): tlačítka se dělí o šířku rovným dílem. */
  fullWidth?: boolean
  className?: string
}

/** Přihlášený uživatel s tlačítkem Odhlásit, nebo odkazy na přihlášení a registraci. */
export function UserStatus({ onAction, fullWidth = false, className }: UserStatusProps) {
  const { status, user, logout } = useAuth()
  const navigate = useNavigate()
  const { showToast } = useToast()

  if (status === 'loading') return null

  if (status === 'authenticated' && user) {
    return (
      <div
        className={cn('flex items-center gap-3 text-sm', fullWidth && 'justify-between', className)}
      >
        <span className="text-fg-muted min-w-0 truncate">
          Přihlášen jako{' '}
          <Link
            to="/account"
            onClick={onAction}
            title="Můj účet"
            className="text-fg font-semibold hover:underline"
          >
            {user.username}
          </Link>
        </span>
        <Button
          variant="secondary"
          size="sm"
          onClick={async () => {
            onAction?.()
            // Nejdřív odejít z případné chráněné stránky, jinak by po odhlášení
            // ProtectedRoute přesměrovala na přihlášení. Nahrazení historie nezdrží ani
            // dotaz na neuložené úpravy konfigurace.
            navigate('/', { replace: true })
            await logout()
            showToast('Byli jste odhlášeni.', 'info')
          }}
        >
          Odhlásit
        </Button>
      </div>
    )
  }

  return (
    <div className={cn('flex items-center gap-2 text-sm', className)}>
      <Link
        to="/login"
        onClick={onAction}
        className={cn(
          buttonClasses(fullWidth ? 'secondary' : 'ghost', 'sm'),
          fullWidth && 'flex-1',
        )}
      >
        Přihlásit se
      </Link>
      <Link
        to="/register"
        onClick={onAction}
        className={cn(buttonClasses('primary', 'sm'), fullWidth && 'flex-1')}
      >
        Registrace
      </Link>
    </div>
  )
}
