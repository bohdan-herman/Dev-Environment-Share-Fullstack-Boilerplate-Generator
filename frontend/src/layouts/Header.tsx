import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { Link, NavLink } from 'react-router'

import { CloseIcon, MenuIcon } from '../components/icons'

import { useAuth } from '../features/auth/useAuth'
import { UserStatus } from '../features/auth/UserStatus'
import { ThemeToggle } from '../features/theme/ThemeToggle'
import { useScrolled } from '../hooks/useScrolled'
import { cn } from '../lib/cn'

const NAV_LINKS = [
  { to: '/projects', label: 'Moje projekty', end: true },
  { to: '/projects/new', label: 'Přidat projekt', end: true },
]

/** V mobilním menu je navíc odkaz na účet (na širší obrazovce vede na účet jméno uživatele). */
const MOBILE_LINKS = [...NAV_LINKS, { to: '/account', label: 'Můj účet', end: true }]

function navLinkClass({ isActive }: { isActive: boolean }) {
  return cn(
    'relative isolate rounded-lg px-3 py-2 text-sm font-medium transition-colors',
    isActive ? 'text-fg' : 'text-fg-muted hover:text-fg',
  )
}

/** Položka mobilního menu – dost velká na pohodlné klepnutí prstem. */
function mobileLinkClass({ isActive }: { isActive: boolean }) {
  return cn(
    'flex items-center rounded-xl px-3 py-3 text-base font-medium transition-colors',
    isActive ? 'bg-surface text-fg' : 'text-fg-muted hover:bg-surface hover:text-fg',
  )
}

/** Podklad aktivní položky – při přechodu na jinou stránku se plynule přesune. */
function ActivePill({ id }: { id: string }) {
  return (
    <motion.span
      layoutId={id}
      className="bg-surface border-border absolute inset-0 -z-10 rounded-lg border"
      transition={{ type: 'spring', bounce: 0.2, duration: 0.5 }}
    />
  )
}

/** Hlavička: logo, navigace, přepínač režimu a uživatel. Na mobilu se navigace schová do menu. */
export function Header() {
  const { status } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const scrolled = useScrolled()
  const closeMenu = () => setMenuOpen(false)
  const links = status === 'authenticated' ? NAV_LINKS : []

  return (
    <header
      aria-label="Hlavička webu"
      // Nahoře je hlavička průhledná (prosvítá pozadí stránky), po odrolování dostane
      // poloprůhledný podklad s rozostřením, aby obsah pod ní nerušil.
      className={cn(
        'sticky top-0 z-40 border-b transition-[background-color,border-color,backdrop-filter] duration-300',
        menuOpen
          ? 'border-border/60 bg-bg/95 backdrop-blur-xl'
          : scrolled
            ? 'border-border/60 bg-bg/70 backdrop-blur-xl'
            : 'border-transparent bg-transparent',
      )}
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4">
        <Link to="/" onClick={closeMenu} className="group flex items-center gap-2.5 font-bold">
          <span
            aria-hidden="true"
            className="from-primary to-accent text-on-primary grid size-8 place-items-center rounded-lg bg-gradient-to-br text-sm shadow-[0_6px_20px_-6px_var(--app-glow)] transition-transform duration-300 group-hover:scale-105 group-hover:rotate-[-6deg]"
          >
            DE
          </span>
          <span className="tracking-tight">Dev Env Share</span>
        </Link>

        {links.length > 0 && (
          <nav aria-label="Hlavní navigace" className="hidden items-center gap-1 md:flex">
            {links.map((link) => (
              <NavLink key={link.to} to={link.to} end={link.end} className={navLinkClass}>
                {({ isActive }) => (
                  <>
                    {isActive && <ActivePill id="nav-pill" />}
                    {link.label}
                  </>
                )}
              </NavLink>
            ))}
          </nav>
        )}

        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <UserStatus className="hidden md:flex" />
          <button
            type="button"
            className="text-fg-muted hover:bg-surface hover:text-fg rounded-lg p-2 md:hidden"
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            aria-label={menuOpen ? 'Zavřít menu' : 'Otevřít menu'}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <CloseIcon className="size-5" /> : <MenuIcon className="size-5" />}
          </button>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {menuOpen && (
          <motion.div
            id="mobile-menu"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25 }}
            className="border-border overflow-hidden border-t md:hidden"
          >
            <div className="flex flex-col gap-3 px-4 pt-3 pb-4">
              {links.length > 0 && (
                <nav aria-label="Mobilní navigace" className="flex flex-col gap-1">
                  {MOBILE_LINKS.map((link) => (
                    <NavLink
                      key={link.to}
                      to={link.to}
                      end={link.end}
                      className={mobileLinkClass}
                      onClick={closeMenu}
                    >
                      {link.label}
                    </NavLink>
                  ))}
                </nav>
              )}
              <UserStatus
                onAction={closeMenu}
                fullWidth
                className={cn(links.length > 0 && 'border-border border-t pt-3')}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  )
}
