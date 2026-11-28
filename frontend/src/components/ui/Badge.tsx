import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

type BadgeVariant = 'neutral' | 'primary' | 'success' | 'danger'

const STYLES: Record<BadgeVariant, string> = {
  neutral: 'border-border bg-surface text-fg-muted',
  primary: 'border-primary/30 bg-surface text-link',
  success: 'border-success/30 bg-success-bg text-success',
  danger: 'border-danger/30 bg-danger-bg text-danger',
}

/** Malý štítek, např. jazyk, licence nebo stav projektu. */
export function Badge({
  variant = 'neutral',
  children,
  className,
}: {
  variant?: BadgeVariant
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium',
        STYLES[variant],
        className,
      )}
    >
      {children}
    </span>
  )
}
