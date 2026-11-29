import { Link } from 'react-router'

import { BackendStatus } from '../components/BackendStatus'
import { Badge } from '../components/ui/Badge'
import { buttonClasses } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { useAuth } from '../features/auth/useAuth'

interface Step {
  title: string
  text: string
  /** Funkce vznikne v dalším výstupu projektu. */
  upcoming?: boolean
}

const STEPS: Step[] = [
  {
    title: 'Vložte odkaz',
    text: 'Stačí odkaz na veřejný repozitář na GitHubu. Načteme popis, licenci, strukturu a soubory potřebné ke spuštění.',
  },
  {
    title: 'AI připraví konfiguraci',
    text: 'Umělá inteligence z repozitáře vygeneruje popis projektu a návod i konfiguraci ke spuštění.',
    upcoming: true,
  },
  {
    title: 'Spusťte a sdílejte',
    text: 'Projekt spustíte lokálně nebo přímo v prohlížeči a ověřené prostředí sdílíte s ostatními.',
    upcoming: true,
  },
]

function HeroActions() {
  const { status } = useAuth()

  if (status === 'authenticated') {
    return (
      <>
        <Link to="/projects/new" className={buttonClasses('primary')}>
          Přidat projekt
        </Link>
        <Link to="/projects" className={buttonClasses('secondary')}>
          Moje projekty
        </Link>
      </>
    )
  }

  return (
    <>
      <Link to="/register" className={buttonClasses('primary')}>
        Začít zdarma
      </Link>
      <Link to="/login" className={buttonClasses('secondary')}>
        Mám účet
      </Link>
    </>
  )
}

/** Úvodní stránka – co platforma dělá a jak začít. */
export function HomePage() {
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-16 px-4 py-16">
      <section className="flex flex-col items-center gap-6 text-center">
        <Badge variant="primary">Dev Environment Share</Badge>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight sm:text-5xl">
          Spusťte cizí projekt bez zdlouhavého nastavování
        </h1>
        <p className="text-fg-muted max-w-2xl text-lg">
          Vložte odkaz na repozitář a připravíme vše potřebné ke spuštění. Ověřená vývojová
          prostředí sdílíte s ostatními vývojáři na jednom místě.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <HeroActions />
        </div>
      </section>

      <section aria-labelledby="jak-to-funguje" className="flex flex-col gap-6">
        <h2 id="jak-to-funguje" className="text-center text-2xl font-bold">
          Jak to funguje
        </h2>
        <ol className="grid gap-4 md:grid-cols-3">
          {STEPS.map((step, index) => (
            <Card as="li" key={step.title} className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                <span
                  aria-hidden="true"
                  className="bg-primary text-on-primary grid size-8 place-items-center rounded-full text-sm font-bold"
                >
                  {index + 1}
                </span>
                {step.upcoming && <Badge>Připravujeme</Badge>}
              </div>
              <h3 className="font-semibold">{step.title}</h3>
              <p className="text-fg-muted text-sm">{step.text}</p>
            </Card>
          ))}
        </ol>
      </section>

      <section className="mx-auto w-full max-w-md">
        <BackendStatus />
      </section>
    </main>
  )
}
