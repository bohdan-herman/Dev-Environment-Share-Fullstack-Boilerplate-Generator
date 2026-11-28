import type { HTMLAttributes } from 'react'

import { cn } from '../../lib/cn'

interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: 'div' | 'section' | 'article' | 'li'
  /** Karta reaguje na najetí myší (např. celá je odkazem). */
  interactive?: boolean
}

/** Ohraničená plocha pro seskupení obsahu. */
export function Card({ as: Tag = 'div', interactive = false, className, ...props }: CardProps) {
  return (
    <Tag
      className={cn(
        'border-border bg-surface-raised rounded-xl border p-4',
        interactive && 'hover:border-primary transition-shadow hover:shadow-sm',
        className,
      )}
      {...props}
    />
  )
}
