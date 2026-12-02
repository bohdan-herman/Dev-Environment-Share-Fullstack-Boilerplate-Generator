import { cn } from '../lib/cn'

/**
 * Pozadí sekce: jemná mřížka a dvě pomalu se pohybující barevné záře („aurora“).
 * Je čistě dekorativní a leží pod obsahem.
 */
export function Backdrop({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      // Ke spodnímu okraji se pozadí ztrácí, aby sekce nekončila ostrou hranou.
      className={cn(
        'pointer-events-none absolute inset-0 -z-10 [mask-image:linear-gradient(to_bottom,#000_55%,transparent)]',
        className,
      )}
    >
      <div className="bg-grid absolute inset-0" />
      <div className="animate-aurora bg-primary/25 absolute -top-40 left-[8%] size-[34rem] rounded-full blur-[120px]" />
      <div className="animate-aurora bg-accent/20 absolute top-10 right-[4%] size-[28rem] rounded-full blur-[120px] [animation-delay:-9s]" />
    </div>
  )
}
