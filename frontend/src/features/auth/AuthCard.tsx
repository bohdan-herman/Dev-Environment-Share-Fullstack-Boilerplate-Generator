import type { ReactNode } from 'react'

import { Backdrop } from '../../components/Backdrop'
import { Reveal } from '../../components/motion/Reveal'
import { Card } from '../../components/ui/Card'
import { Scene3D } from '../three/Scene3D'

interface AuthCardProps {
  title: string
  subtitle: string
  children: ReactNode
  /** Odkaz na druhou stránku (např. „Nemáte účet? Zaregistrujte se“). */
  footer: ReactNode
}

/**
 * Rámeček stránek přihlášení a registrace: formulář v kartě vlevo,
 * na širokých obrazovkách vpravo 3D scéna.
 */
export function AuthCard({ title, subtitle, children, footer }: AuthCardProps) {
  return (
    <main className="relative isolate -mt-16 overflow-hidden pt-16">
      <Backdrop />
      <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-10 px-4 py-8 sm:py-16 lg:grid-cols-2">
        <div className="mx-auto flex w-full max-w-md flex-col gap-6">
          <Reveal className="flex flex-col gap-1 text-center">
            <h1 className="text-3xl font-bold">{title}</h1>
            <p className="text-fg-muted">{subtitle}</p>
          </Reveal>
          <Reveal delay={0.08}>
            <Card className="p-4 shadow-[0_30px_80px_-40px_var(--app-glow)] sm:p-6">
              {children}
            </Card>
          </Reveal>
          <Reveal as="p" delay={0.16} className="text-fg-muted text-center text-sm">
            {footer}
          </Reveal>
        </div>

        <Reveal delay={0.2} className="hidden lg:block">
          <Scene3D compact className="h-[520px] w-full" />
        </Reveal>
      </div>
    </main>
  )
}
