import { Link } from 'react-router'

import { buttonClasses } from '../components/ui/buttonStyles'

/** Stránka pro neexistující adresu. */
export function NotFoundPage() {
  return (
    <main className="mx-auto flex max-w-xl flex-col items-center gap-4 px-4 py-20 text-center">
      <p aria-hidden="true" className="text-fg-subtle text-6xl font-bold">
        404
      </p>
      <h1 className="text-2xl font-bold">Stránka nenalezena</h1>
      <p className="text-fg-muted">
        Adresa, kterou hledáte, neexistuje. Možná je v odkazu překlep, nebo byla stránka přesunuta.
      </p>
      <Link to="/" className={buttonClasses()}>
        Zpět na úvod
      </Link>
    </main>
  )
}
