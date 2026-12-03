import { useCallback, useState } from 'react'

import { disconnectGitHub, getGitHubStatus, startGitHubConnect } from '../../api/github'
import { GitHubLogo } from '../../components/brandLogos'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Skeleton'
import { useApiData } from '../../hooks/useApiData'
import { browser } from '../../lib/navigation'
import { formErrorMessage } from '../auth/validation'
import { formatDate } from '../projects/format'
import { useToast } from '../toast/useToast'
import { RateLimitMeter } from './RateLimitMeter'

const BENEFITS = [
  'Vlastní limit 5 000 požadavků na GitHub za hodinu místo sdíleného limitu serveru.',
  'Při přidání projektu vyberete z vlastních repozitářů.',
  'Aplikace vidí jen váš veřejný profil a e-mail – k soukromým repozitářům přístup nemá.',
]

/** Karta připojení GitHubu na stránce Můj účet. */
export function GitHubConnection({ error }: { error: string | null }) {
  const { showToast } = useToast()
  const load = useCallback((signal: AbortSignal) => getGitHubStatus(signal), [])
  const { data: status, loading, reload } = useApiData(load)
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  async function connect() {
    setBusy(true)
    setActionError(null)
    try {
      browser.goTo(await startGitHubConnect())
    } catch (caught) {
      setActionError(formErrorMessage(caught))
      setBusy(false)
    }
  }

  async function disconnect() {
    setBusy(true)
    setActionError(null)
    try {
      await disconnectGitHub()
      showToast('GitHub byl odpojen.', 'info')
      reload()
    } catch (caught) {
      setActionError(formErrorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card as="section" aria-labelledby="github-pripojeni" className="flex flex-col gap-4 p-5">
      <div className="flex items-center gap-3">
        <span className="bg-fg text-bg grid size-10 place-items-center rounded-xl">
          <GitHubLogo className="size-6" />
        </span>
        <div>
          <h2 id="github-pripojeni" className="font-semibold">
            GitHub
          </h2>
          <p className="text-fg-subtle text-sm">
            {status?.connected ? 'Připojeno' : 'Nepřipojeno'}
          </p>
        </div>
      </div>

      {(actionError ?? error) && <Alert variant="error">{actionError ?? error}</Alert>}

      {loading && <Skeleton className="h-24" />}

      {status?.connected && (
        <>
          <p className="text-sm">
            Připojeno jako <strong>@{status.login}</strong>
            {status.connected_at && (
              <span className="text-fg-subtle"> od {formatDate(status.connected_at)}</span>
            )}
            . Požadavky na GitHub jdou z vašeho vlastního limitu.
          </p>
          {status.rate_limit && (
            <RateLimitMeter limit={status.rate_limit} label="Váš limit požadavků na GitHub" />
          )}
          <Button variant="secondary" className="self-start" loading={busy} onClick={disconnect}>
            Odpojit GitHub
          </Button>
        </>
      )}

      {status && !status.connected && (
        <>
          <div className="flex flex-col gap-2">
            {BENEFITS.map((benefit) => (
              <p key={benefit} className="text-fg-muted flex items-start gap-2 text-sm">
                <span aria-hidden="true" className="text-success">
                  ✓
                </span>
                {benefit}
              </p>
            ))}
          </div>
          {status.rate_limit && (
            <RateLimitMeter
              limit={status.rate_limit}
              label="Sdílený limit serveru (bez připojení)"
            />
          )}
          <Button className="self-start" loading={busy} onClick={connect}>
            <GitHubLogo className="size-4" />
            Připojit GitHub
          </Button>
        </>
      )}
    </Card>
  )
}
