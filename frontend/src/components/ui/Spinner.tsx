import { cn } from '../../lib/cn'

interface SpinnerProps {
  /** Text pro čtečky obrazovky (vizuálně skrytý). */
  label?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
  /** Jen grafika bez textu (např. v tlačítku, které stav ohlašuje samo přes aria-busy). */
  decorative?: boolean
}

const SIZES = { sm: 'size-4', md: 'size-6', lg: 'size-10' }

/** Točící se kolečko pro stav načítání. */
export function Spinner({
  label = 'Načítání…',
  size = 'md',
  className,
  decorative = false,
}: SpinnerProps) {
  return (
    <span
      role={decorative ? undefined : 'status'}
      aria-hidden={decorative || undefined}
      className={cn('inline-flex items-center', className)}
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        className={cn('animate-spin text-current', SIZES[size])}
      >
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" opacity="0.25" />
        <path
          d="M22 12a10 10 0 0 0-10-10"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>
      {!decorative && <span className="sr-only">{label}</span>}
    </span>
  )
}
