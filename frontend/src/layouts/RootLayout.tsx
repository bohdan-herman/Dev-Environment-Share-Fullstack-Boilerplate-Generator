import { Outlet } from 'react-router'

import { AuthProvider } from '../features/auth/AuthProvider'
import { Footer } from './Footer'
import { Header } from './Header'

/**
 * Kořen aplikace: hlavička, obsah stránky a patička.
 * Informace o přihlášení jsou dostupné na všech stránkách.
 */
export function RootLayout() {
  return (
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
          <Outlet />
        </div>
        <Footer />
      </div>
    </AuthProvider>
  )
}
