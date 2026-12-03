import type { ProjectQuota } from '../../api/projects'
import { cn } from '../../lib/cn'

/** Počet projektů vůči limitu – text a tenký ukazatel zaplnění. */
export function QuotaMeter({ quota }: { quota: ProjectQuota }) {
  const ratio = Math.min(quota.used / quota.limit, 1)
  const full = quota.remaining === 0
  return (
    <div className="flex items-center gap-3">
      <p className={cn('text-sm', full ? 'text-danger' : 'text-fg-subtle')}>
        Projekty: {quota.used} z {quota.limit}
      </p>
      <div
        role="meter"
        aria-label="Využití limitu projektů"
        aria-valuemin={0}
        aria-valuemax={quota.limit}
        aria-valuenow={quota.used}
        className="bg-surface h-1.5 w-32 overflow-hidden rounded-full"
      >
        <div
          className={cn('h-full rounded-full', full ? 'bg-danger' : 'bg-primary')}
          style={{ width: `${ratio * 100}%` }}
        />
      </div>
    </div>
  )
}
