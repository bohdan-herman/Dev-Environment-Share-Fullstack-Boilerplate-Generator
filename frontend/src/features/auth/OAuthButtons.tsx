import { useCallback, type ReactNode } from 'react'

import { listOAuthProviders, oauthStartUrl, type OAuthProvider } from '../../api/auth'
import { GitHubLogo, GoogleLogo } from '../../components/brandLogos'
import { buttonClasses } from '../../components/ui/buttonStyles'
import { useApiData } from '../../hooks/useApiData'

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
