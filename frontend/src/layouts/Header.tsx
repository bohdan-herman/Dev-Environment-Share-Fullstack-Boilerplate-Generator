import { useState } from 'react'
import { Link, NavLink } from 'react-router'

import { useAuth } from '../features/auth/useAuth'
import { UserStatus } from '../features/auth/UserStatus'
import { ThemeToggle } from '../features/theme/ThemeToggle'
import { cn } from '../lib/cn'

const NAV_LINKS = [
  { to: '/projects', label: 'Moje projekty', end: true },
  { to: '/projects/new', label: 'Přidat projekt', end: true },
]

function navLinkClass({ isActive }: { isActive: boolean }) {
  return cn(
    'rounded-lg px-3 py-2 text-sm font-medium',
    isActive ? 'bg-surface text-fg' : 'text-fg-muted hover:bg-surface hover:text-fg',
  )
}

/** Hlavička: logo, navigace, přepínač režimu a uživatel. Na mobilu se navigace schová do menu. */
export function Header() {
  const { status } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const closeMenu = () => setMenuOpen(false)
  const links = status === 'authenticated' ? NAV_LINKS : []

  return (
    <header aria-label="Hlavička webu" className="border-border bg-bg border-b">
      <div className="mx-auto flex h-16 max-w-5xl items-center gap-4 px-4">
        <Link to="/" onClick={closeMenu} className="flex items-center gap-2 font-bold">
          <span
            aria-hidden="true"
            className="bg-primary text-on-primary grid size-8 place-items-center rounded-lg text-sm"
          >
            DE
          </span>
          <span>Dev Env Share</span>
        </Link>

        {links.length > 0 && (
          <nav aria-label="Hlavní navigace" className="hidden items-center gap-1 md:flex">
            {links.map((link) => (
              <NavLink key={link.to} to={link.to} end={link.end} className={navLinkClass}>
                {link.label}
              </NavLink>
            ))}
          </nav>
        )}

        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <UserStatus className="hidden md:flex" />
          <button
            type="button"
            className="text-fg-muted hover:bg-surface rounded-lg p-2 md:hidden"
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            aria-label={menuOpen ? 'Zavřít menu' : 'Otevřít menu'}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span aria-hidden="true" className="block size-5 text-center leading-5">
              {menuOpen ? '✕' : '☰'}
            </span>
          </button>
        </div>
      </div>

      {menuOpen && (
        <div id="mobile-menu" className="border-border border-t px-4 py-3 md:hidden">
          {links.length > 0 && (
            <nav aria-label="Mobilní navigace" className="flex flex-col gap-1 pb-3">
              {links.map((link) => (
                <NavLink
                  key={link.to}
                  to={link.to}
                  end={link.end}
                  className={navLinkClass}
                  onClick={closeMenu}
                >
                  {link.label}
                </NavLink>
              ))}
            </nav>
          )}
          <UserStatus onAction={closeMenu} className="flex-wrap" />
        </div>
      )}
    </header>
  )
}
