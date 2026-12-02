import type { HTMLAttributes, PointerEvent } from 'react'

import { cn } from '../../lib/cn'

interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: 'div' | 'section' | 'article' | 'li'
  /** Karta reaguje na najetí myší (např. celá je odkazem). */
  interactive?: boolean
}

/** Uloží polohu kurzoru do proměnných --mx/--my – podle nich svítí „reflektor“ na kartě. */
function trackPointer(event: PointerEvent<HTMLElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  event.currentTarget.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  event.currentTarget.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

/** Ohraničená plocha pro seskupení obsahu. */
export function Card({
  as: Tag = 'div',
  interactive = false,
  className,
  onPointerMove,
  ...props
}: CardProps) {
  return (
    <Tag
      className={cn(
        'border-border bg-surface-raised/80 rounded-xl border p-4 backdrop-blur-sm',
        interactive &&
          'relative isolate overflow-hidden transition-[transform,border-color,box-shadow] duration-300 ' +
            'hover:border-primary/50 hover:-translate-y-0.5 hover:shadow-[0_20px_40px_-24px_var(--app-glow)] ' +
            'before:pointer-events-none before:absolute before:inset-0 before:-z-10 before:opacity-0 ' +
            'before:transition-opacity before:duration-300 hover:before:opacity-100 ' +
            'before:bg-[radial-gradient(320px_circle_at_var(--mx,50%)_var(--my,50%),var(--app-spotlight),transparent_70%)]',
        className,
      )}
      onPointerMove={
        interactive
          ? (event) => {
              trackPointer(event)
              onPointerMove?.(event)
            }
          : onPointerMove
      }
      {...props}
    />
  )
}
