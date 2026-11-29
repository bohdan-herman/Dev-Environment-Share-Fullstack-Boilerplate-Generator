import { Component, type ErrorInfo, type ReactNode } from 'react'

import { Button } from './ui/Button'
import { buttonClasses } from './ui/buttonStyles'

interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  hasError: boolean
}

/**
 * Zachytí neočekávanou chybu při vykreslování stránky. Místo prázdné bílé stránky
 * ukáže srozumitelnou hlášku; hlavička a patička zůstanou funkční.
 * (Error boundary v Reactu zatím musí být třídní komponenta.)
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Podrobnosti jen do konzole pro vývojáře, uživatel je nevidí.
    console.error('Neočekávaná chyba při vykreslování:', error, info.componentStack)
  }

  render() {
    if (!this.state.hasError) return this.props.children

    return (
      <main className="mx-auto flex max-w-xl flex-col items-center gap-4 px-4 py-20 text-center">
        <p aria-hidden="true" className="text-5xl">
          ⚠️
        </p>
        <h1 className="text-2xl font-bold">Něco se pokazilo</h1>
        <p className="text-fg-muted">
          Při zobrazení stránky došlo k neočekávané chybě. Zkuste stránku načíst znovu.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button onClick={() => window.location.reload()}>Načíst znovu</Button>
          <a href="/" className={buttonClasses('secondary')}>
            Zpět na úvod
          </a>
        </div>
      </main>
    )
  }
}
