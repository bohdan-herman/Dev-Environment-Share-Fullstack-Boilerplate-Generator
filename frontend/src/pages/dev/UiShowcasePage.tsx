import { useState, type ReactNode } from 'react'

import { Alert } from '../../components/ui/Alert'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { buttonClasses } from '../../components/ui/buttonStyles'
import { Card } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { FormField } from '../../components/ui/FormField'
import { Spinner } from '../../components/ui/Spinner'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  )
}

/**
 * Přehled UI komponent ve všech variantách (jen ve vývojovém režimu, /dev/ui).
 * Slouží ke kontrole vzhledu ve světlém i tmavém režimu.
 */
export function UiShowcasePage() {
  const [loading, setLoading] = useState(false)
  const toggleDark = () => document.documentElement.classList.toggle('dark')

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-8 px-4 py-12">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">UI komponenty</h1>
        <Button variant="secondary" size="sm" onClick={toggleDark}>
          Přepnout režim
        </Button>
      </header>

      <Section title="Button">
        <div className="flex flex-wrap items-center gap-3">
          <Button>Primární</Button>
          <Button variant="secondary">Sekundární</Button>
          <Button variant="danger">Smazat</Button>
          <Button variant="ghost">Odkaz</Button>
          <Button size="sm">Malé</Button>
          <Button disabled>Zakázané</Button>
          <Button
            loading={loading}
            onClick={() => {
              setLoading(true)
              setTimeout(() => setLoading(false), 1500)
            }}
          >
            {loading ? 'Ukládám…' : 'Uložit'}
          </Button>
          <a href="#odkaz" className={buttonClasses('secondary', 'sm')}>
            Odkaz jako tlačítko
          </a>
        </div>
      </Section>

      <Section title="FormField">
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="E-mail" placeholder="jan@example.cz" hint="Nápověda pod polem." />
          <FormField
            label="Heslo"
            type="password"
            defaultValue="x"
            error="Heslo je příliš krátké."
          />
          <FormField label="Zakázané" disabled defaultValue="Nelze upravit" />
        </div>
      </Section>

      <Section title="Alert">
        <Alert variant="error" title="Chyba">
          Nesprávný e-mail nebo heslo.
        </Alert>
        <Alert variant="success">Projekt byl přidán.</Alert>
        <Alert>Repozitář je velký, uložena je jen část struktury.</Alert>
      </Section>

      <Section title="Badge">
        <div className="flex flex-wrap gap-2">
          <Badge>Python</Badge>
          <Badge variant="primary">Rozpracovaný</Badge>
          <Badge variant="success">Zveřejněný</Badge>
          <Badge variant="danger">Archivovaný</Badge>
        </div>
      </Section>

      <Section title="Card">
        <div className="grid gap-3 sm:grid-cols-2">
          <Card>
            <h3 className="font-semibold">Obyčejná karta</h3>
            <p className="text-fg-muted text-sm">Ohraničená plocha s obsahem.</p>
          </Card>
          <Card interactive>
            <h3 className="font-semibold">Interaktivní karta</h3>
            <p className="text-fg-muted text-sm">Reaguje na najetí myší.</p>
          </Card>
        </div>
      </Section>

      <Section title="Spinner">
        <div className="text-link flex items-center gap-4">
          <Spinner size="sm" />
          <Spinner />
          <Spinner size="lg" />
        </div>
      </Section>

      <Section title="EmptyState">
        <EmptyState
          icon="📦"
          title="Zatím nemáte žádný projekt"
          description="Přidejte první projekt odkazem na veřejný repozitář na GitHubu."
          action={<Button>Přidat projekt</Button>}
        />
      </Section>
    </main>
  )
}
