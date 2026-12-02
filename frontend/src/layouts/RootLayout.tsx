import { Outlet, useLocation } from 'react-router'

import { ErrorBoundary } from '../components/ErrorBoundary'
import { MotionProvider } from '../components/motion/MotionProvider'
import { PageTransition } from '../components/motion/PageTransition'
import { AuthProvider } from '../features/auth/AuthProvider'
import { ToastProvider } from '../features/toast/ToastProvider'
import { Footer } from './Footer'
import { Header } from './Header'

/**
 * Kořen aplikace: hlavička, obsah stránky a patička.
 * Oznámení a informace o přihlášení jsou dostupné na všech stránkách.
 */
export function RootLayout() {
  const location = useLocation()

  return (
    <MotionProvider>
      <ToastProvider>
        <AuthProvider>
          <div className="flex min-h-screen flex-col">
            <a
              href="#obsah"
              className="bg-primary text-on-primary sr-only rounded-lg px-3 py-2 focus:not-sr-only focus:absolute focus:top-2 focus:left-2"
            >
              Přeskočit na obsah
            </a>
            <Header />
            <div id="obsah" className="flex-1">
              {/* Klíč podle adresy: po přechodu na jinou stránku se chybový stav zruší. */}
              <ErrorBoundary key={location.pathname}>
                <PageTransition key={location.pathname}>
                  <Outlet />
                </PageTransition>
              </ErrorBoundary>
            </div>
            <Footer />
          </div>
        </AuthProvider>
      </ToastProvider>
    </MotionProvider>
  )
}
