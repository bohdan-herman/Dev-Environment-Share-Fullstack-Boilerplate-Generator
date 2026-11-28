import type { InputHTMLAttributes } from 'react'

import { cn } from '../../lib/cn'

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  /** Pole obsahuje chybu – červené ohraničení a aria-invalid. */
  invalid?: boolean
}

/** Samotné textové pole. Většinou se používá přes FormField (s popiskem a chybou). */
export function Input({ invalid = false, className, ...props }: InputProps) {
  return (
    <input
      aria-invalid={invalid || undefined}
      className={cn(
        'bg-surface-raised text-fg w-full rounded-lg border px-3 py-2 outline-none',
        'placeholder:text-fg-subtle focus:ring-focus focus:ring-2 disabled:opacity-60',
        invalid ? 'border-danger' : 'border-border',
        className,
      )}
      {...props}
    />
  )
}
