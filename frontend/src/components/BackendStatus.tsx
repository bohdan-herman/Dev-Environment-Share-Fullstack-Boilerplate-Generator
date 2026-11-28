import { useEffect, useState } from 'react'

import { fetchBackendStatus, type BackendStatus as Status, type ServiceStatus } from '../api/health'

const LABELS: Record<ServiceStatus, string> = {
  ok: 'v pořádku',
  error: 'nedostupný',
}

function StatusRow({ name, status }: { name: string; status: ServiceStatus | 'loading' }) {
  const text = status === 'loading' ? 'ověřuji…' : LABELS[status]
  const color = status === 'ok' ? 'bg-success' : status === 'error' ? 'bg-danger' : 'bg-fg-subtle'

  return (
    <li className="flex items-center justify-between gap-4 py-2">
      <span className="font-medium">{name}</span>
      <span className="text-fg-muted flex items-center gap-2 text-sm">
        <span aria-hidden="true" className={`size-2.5 rounded-full ${color}`} />
        <span data-testid={`status-${name.toLowerCase()}`}>{text}</span>
      </span>
    </li>
  )
}

/** Zobrazí stav backendu a databáze. */
export function BackendStatus() {
  const [status, setStatus] = useState<Status | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchBackendStatus(controller.signal)
      .then(setStatus)
      .catch(() => {
        // Požadavek byl zrušen (komponenta zmizela) – stav se už nenastavuje.
      })
    return () => controller.abort()
  }, [])

  return (
    <section aria-label="Stav služeb" className="border-border rounded-xl border p-4">
      <h2 className="text-fg-subtle mb-2 text-sm font-semibold tracking-wide uppercase">
        Stav služeb
      </h2>
      <ul className="divide-border divide-y">
        <StatusRow name="Backend" status={status?.server ?? 'loading'} />
        <StatusRow name="Databáze" status={status?.database ?? 'loading'} />
      </ul>
    </section>
  )
}
