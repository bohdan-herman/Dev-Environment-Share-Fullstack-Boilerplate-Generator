import type { ComponentProps } from 'react'

import { cn } from '../../lib/cn'

interface TextareaProps extends ComponentProps<'textarea'> {
  /** Pole obsahuje chybu – červené ohraničení a aria-invalid. */
  invalid?: boolean
}

/** Víceřádkové textové pole. Vzhled odpovídá komponentě Input. */
export function Textarea({ invalid = false, className, ...props }: TextareaProps) {
  return (
    <textarea
      aria-invalid={invalid || undefined}
      className={cn(
        'bg-bg text-fg w-full rounded-lg border px-3 py-2 outline-none',
        'placeholder:text-fg-subtle focus:ring-focus focus:ring-2 disabled:opacity-60',
        invalid ? 'border-danger' : 'border-border',
        className,
      )}
      {...props}
    />
  )
}
