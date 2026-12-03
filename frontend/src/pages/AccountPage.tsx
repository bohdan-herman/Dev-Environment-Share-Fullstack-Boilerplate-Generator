import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'

import { Reveal } from '../components/motion/Reveal'
import { Card } from '../components/ui/Card'
import { useAuth } from '../features/auth/useAuth'
import { GitHubConnection } from '../features/github/GitHubConnection'
import { githubErrorMessage } from '../features/github/githubErrors'
import { formatDate } from '../features/projects/format'
import { useToast } from '../features/toast/useToast'

/** Můj účet – profil a připojení GitHubu. */
export function AccountPage() {
  const { user } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const { showToast } = useToast()
  const params = new URLSearchParams(location.search)
  // Návrat z GitHubu: ?github=connected, nebo ?github_error=<kód>.
  const [error] = useState(() => githubErrorMessage(params.get('github_error')))
  const connected = params.get('github') === 'connected'

  useEffect(() => {
    if (!connected) return
    showToast('GitHub je připojený.')
    // Parametr z adresy odstranit, aby se oznámení neukázalo znovu po obnovení stránky.
    navigate('/account', { replace: true })
  }, [connected, navigate, showToast])

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8 sm:py-12">
      <Reveal>
        <h1 className="text-3xl font-bold">Můj účet</h1>
      </Reveal>

      {user && (
        <Reveal delay={0.05}>
          <Card as="section" aria-label="Profil" className="p-5">
            <dl className="grid gap-4 sm:grid-cols-3">
              <div>
                <dt className="text-fg-subtle text-xs">Uživatelské jméno</dt>
                <dd className="font-medium">{user.username}</dd>
              </div>
              <div className="min-w-0">
                <dt className="text-fg-subtle text-xs">E-mail</dt>
                <dd className="truncate font-medium">{user.email}</dd>
              </div>
              <div>
                <dt className="text-fg-subtle text-xs">Členem od</dt>
                <dd className="font-medium">{formatDate(user.created_at)}</dd>
              </div>
            </dl>
          </Card>
        </Reveal>
      )}

      <Reveal delay={0.1}>
        <GitHubConnection error={error} />
      </Reveal>
    </main>
  )
}
