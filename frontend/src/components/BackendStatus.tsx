import { useEffect, useState } from 'react'

import { fetchBackendStatus, type BackendStatus as Status, type ServiceStatus } from '../api/health'

const LABELS: Record<ServiceStatus, string> = {
  ok: 'v pořádku',
  error: 'nedostupný',
}

function StatusRow({ name, status }: { name: string; status: ServiceStatus | 'loading' }) {
  const text = status === 'loading' ? 'ověřuji…' : LABELS[status]
  const color =
    status === 'ok' ? 'bg-green-500' : status === 'error' ? 'bg-red-500' : 'bg-slate-300'

  return (
    <li className="flex items-center justify-between gap-4 py-2">
      <span className="font-medium">{name}</span>
      <span className="flex items-center gap-2 text-sm text-slate-600">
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
    <section aria-label="Stav služeb" className="rounded-xl border border-slate-200 p-4">
      <h2 className="mb-2 text-sm font-semibold tracking-wide text-slate-500 uppercase">
        Stav služeb
      </h2>
      <ul className="divide-y divide-slate-100">
        <StatusRow name="Backend" status={status?.server ?? 'loading'} />
        <StatusRow name="Databáze" status={status?.database ?? 'loading'} />
      </ul>
    </section>
  )
}
