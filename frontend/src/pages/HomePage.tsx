import { BackendStatus } from '../components/BackendStatus'

/** Úvodní stránka. Plnohodnotný obsah dostane v etapě 26. */
export function HomePage() {
  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-6 px-4 py-12">
      <header>
        <h1 className="text-3xl font-bold">Dev Environment Share</h1>
        <p className="text-fg-muted mt-2">
          Sdílení vývojových prostředí a generátor nových projektů.
        </p>
      </header>
      <BackendStatus />
    </main>
  )
}
