import { Link } from 'react-router'

import { Backdrop } from '../components/Backdrop'
import { Reveal } from '../components/motion/Reveal'
import { buttonClasses } from '../components/ui/buttonStyles'

/** Stránka pro neexistující adresu. */
export function NotFoundPage() {
  return (
    <main className="relative isolate -mt-16 overflow-hidden pt-16">
      <Backdrop />
      <Reveal className="mx-auto flex max-w-xl flex-col items-center gap-4 px-4 py-24 text-center">
        <p aria-hidden="true" className="text-gradient text-8xl font-bold tracking-tighter">
          404
        </p>
        <h1 className="text-2xl font-bold">Stránka nenalezena</h1>
        <p className="text-fg-muted">
          Adresa, kterou hledáte, neexistuje. Možná je v odkazu překlep, nebo byla stránka
          přesunuta.
        </p>
        <Link to="/" className={buttonClasses()}>
          Zpět na úvod
        </Link>
      </Reveal>
    </main>
  )
}
