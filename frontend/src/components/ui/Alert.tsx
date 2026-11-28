import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

type AlertVariant = 'error' | 'success' | 'info'

interface AlertProps {
  variant?: AlertVariant
  title?: string
  children: ReactNode
  className?: string
}

const STYLES: Record<AlertVariant, string> = {
  error: 'border-danger/30 bg-danger-bg text-danger',
  success: 'border-success/30 bg-success-bg text-success',
  info: 'border-border bg-surface text-fg-muted',
}

/**
 * Hláška. Chyba má role="alert" (čtečka ji přečte hned), ostatní role="status".
 */
export function Alert({ variant = 'info', title, children, className }: AlertProps) {
  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={cn('rounded-lg border px-3 py-2 text-sm', STYLES[variant], className)}
    >
      {title && <p className="font-semibold">{title}</p>}
      <div>{children}</div>
    </div>
  )
}
