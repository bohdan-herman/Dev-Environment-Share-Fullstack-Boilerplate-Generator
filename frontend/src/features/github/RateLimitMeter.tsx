import type { RateLimit } from '../../api/github'
import { formatNumber } from '../projects/format'

/** Kolik požadavků na GitHub zbývá a kdy se limit obnoví. */
export function RateLimitMeter({ limit, label }: { limit: RateLimit; label: string }) {
  const ratio = limit.limit > 0 ? limit.remaining / limit.limit : 0
  const reset = new Date(limit.reset_at).toLocaleTimeString('cs-CZ', {
    hour: '2-digit',
    minute: '2-digit',
  })
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="text-fg-muted">{label}</span>
        <span className="font-medium">
          zbývá {formatNumber(limit.remaining)} z {formatNumber(limit.limit)}
        </span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={limit.limit}
        aria-valuenow={limit.remaining}
        className="bg-surface h-2 overflow-hidden rounded-full"
      >
        <div
          className="from-primary to-accent h-full rounded-full bg-gradient-to-r"
          style={{ width: `${Math.round(ratio * 100)}%` }}
        />
      </div>
      <p className="text-fg-subtle text-xs">Limit se obnoví v {reset}.</p>
    </div>
  )
}
