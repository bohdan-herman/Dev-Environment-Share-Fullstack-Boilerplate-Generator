import { useCallback, type ReactNode } from 'react'

import { listOAuthProviders, oauthStartUrl, type OAuthProvider } from '../../api/auth'
import { buttonClasses } from '../../components/ui/buttonStyles'
import { useApiData } from '../../hooks/useApiData'

function GitHubLogo() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="currentColor">
      <path d="M12 .3a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6v-2c-3.3.7-4-1.6-4-1.6-.6-1.4-1.4-1.8-1.4-1.8-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1.1 1.8 2.8 1.3 3.5 1 .1-.8.4-1.3.8-1.6-2.7-.3-5.5-1.3-5.5-5.9 0-1.3.5-2.4 1.2-3.2-.1-.3-.5-1.5.1-3.2 0 0 1-.3 3.3 1.2a11.5 11.5 0 0 1 6 0C17.3 4.7 18.3 5 18.3 5c.7 1.7.2 2.9.1 3.2.8.8 1.2 1.9 1.2 3.2 0 4.6-2.8 5.6-5.5 5.9.4.4.8 1.1.8 2.2v3.3c0 .3.2.7.8.6A12 12 0 0 0 12 .3" />
    </svg>
  )
}

function GoogleLogo() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5">
      <path
        fill="#4285F4"
        d="M23.5 12.3c0-.9-.1-1.7-.2-2.5H12v4.7h6.5a5.5 5.5 0 0 1-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.8z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.2 0 6-1.1 7.9-2.9l-3.9-3c-1.1.7-2.4 1.2-4 1.2-3.1 0-5.8-2.1-6.7-5H1.3v3.1A12 12 0 0 0 12 24z"
      />
      <path fill="#FBBC05" d="M5.3 14.3a7.2 7.2 0 0 1 0-4.6V6.6h-4a12 12 0 0 0 0 10.8z" />
      <path
        fill="#EA4335"
        d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4A12 12 0 0 0 1.3 6.6l4 3.1c.9-2.8 3.6-4.9 6.7-4.9z"
      />
    </svg>
  )
}

const LOGOS: Record<OAuthProvider['id'], ReactNode> = {
  github: <GitHubLogo />,
  google: <GoogleLogo />,
}

/**
 * Tlačítka „Pokračovat přes GitHub / Google“. Zobrazí jen poskytovatele, které má server
 * nastavené; když žádný není (nebo se seznam nepodaří načíst), nezobrazí nic.
 */
export function OAuthButtons({ next }: { next: string }) {
  const load = useCallback((signal: AbortSignal) => listOAuthProviders(signal), [])
  const providers = useApiData(load).data

  if (!providers || providers.length === 0) return null

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        {providers.map((provider) => (
          <a
            key={provider.id}
            href={oauthStartUrl(provider.id, next)}
            className={buttonClasses('secondary', 'md', 'w-full')}
          >
            {LOGOS[provider.id]}
            Pokračovat přes {provider.name}
          </a>
        ))}
      </div>
      <div className="text-fg-subtle flex items-center gap-3 text-xs">
        <span className="bg-border h-px flex-1" />
        nebo e-mailem
        <span className="bg-border h-px flex-1" />
      </div>
    </div>
  )
}
