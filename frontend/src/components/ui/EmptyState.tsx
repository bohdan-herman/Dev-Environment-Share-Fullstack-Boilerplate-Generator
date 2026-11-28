import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

interface EmptyStateProps {
  title: string
  description?: ReactNode
  /** Výzva k akci, např. tlačítko „Přidat první projekt“. */
  action?: ReactNode
  icon?: ReactNode
  className?: string
}

/** Prázdný stav – místo prázdné stránky vysvětlí, co dělat dál. */
export function EmptyState({ title, description, action, icon, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'border-border flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-10 text-center',
        className,
      )}
    >
      {icon && (
        <div aria-hidden="true" className="text-fg-subtle text-4xl">
          {icon}
        </div>
      )}
      <h2 className="text-lg font-semibold">{title}</h2>
      {description && <p className="text-fg-muted max-w-md">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}
