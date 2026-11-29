import type { ReactNode } from 'react'

import { Card } from '../../components/ui/Card'

interface AuthCardProps {
  title: string
  subtitle: string
  children: ReactNode
  /** Odkaz na druhou stránku (např. „Nemáte účet? Zaregistrujte se“). */
  footer: ReactNode
}

/** Rámeček stránek přihlášení a registrace – formulář uprostřed v kartě. */
export function AuthCard({ title, subtitle, children, footer }: AuthCardProps) {
  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-6 px-4 py-12 sm:py-16">
      <div className="flex flex-col gap-1 text-center">
        <h1 className="text-2xl font-bold">{title}</h1>
        <p className="text-fg-muted">{subtitle}</p>
      </div>
      <Card className="p-6">{children}</Card>
      <p className="text-fg-muted text-center text-sm">{footer}</p>
    </main>
  )
}
