import { cn } from '../../lib/cn'

/** Šedý zástupný blok, který naznačuje tvar obsahu během načítání. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn('bg-border animate-pulse rounded-md', className)} />
}
