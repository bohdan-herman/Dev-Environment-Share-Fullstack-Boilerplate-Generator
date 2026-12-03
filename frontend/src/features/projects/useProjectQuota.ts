import { useCallback } from 'react'

import { getProjectQuota, type ProjectQuota } from '../../api/projects'
import { useApiData } from '../../hooks/useApiData'

/**
 * Limit projektů přihlášeného uživatele. Když se ho nepodaří načíst, vrátí null –
 * stránka funguje dál a limit případně ohlásí server při přidání projektu.
 */
export function useProjectQuota(): ProjectQuota | null {
  const load = useCallback((signal: AbortSignal) => getProjectQuota(signal), [])
  return useApiData(load).data
}
