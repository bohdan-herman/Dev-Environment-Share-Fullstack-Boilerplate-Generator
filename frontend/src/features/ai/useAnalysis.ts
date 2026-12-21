import { useCallback, useRef, useState } from 'react'

import {
  getAiStatus,
  getAnalysis,
  listAnalyses,
  startAnalysis,
  type AiStatus,
  type AnalysisSummary,
} from '../../api/ai'
import { ApiError } from '../../api/client'
import { usePolling } from '../../hooks/usePolling'
import { formErrorMessage } from '../auth/validation'

/** Jak často se stránka ptá na stav běžící analýzy. */
export const POLL_INTERVAL_MS = 2_000
/** Po kolika neúspěšných dotazech za sebou se ukáže výpadek spojení. */
const MAX_SILENT_FAILURES = 3

export interface AnalysisState {
  status: AiStatus
  /** Nejnovější analýza projektu (null = projekt se ještě neanalyzoval). */
  latest: AnalysisSummary | null
}

export async function loadAnalysisState(
  projectId: string,
  signal?: AbortSignal,
): Promise<AnalysisState> {
  const [status, analyses] = await Promise.all([
    getAiStatus(signal),
    listAnalyses(projectId, signal),
  ])
  return { status, latest: analyses[0] ?? null }
}

export function isActive(analysis: AnalysisSummary | null): boolean {
  return analysis?.status === 'pending' || analysis?.status === 'running'
}

/**
 * Spuštění analýzy a sledování jejího průběhu.
 * `onSucceeded` se zavolá, když analýza úspěšně skončí (projekt má nová data).
 */
export function useAnalysis(projectId: string, initial: AnalysisState, onSucceeded: () => void) {
  const [state, setState] = useState(initial)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [failures, setFailures] = useState(0)
  const polling = useRef(false)

  const { latest } = state
  const active = isActive(latest)

  const poll = useCallback(async () => {
    // Na pomalém připojení se nový dotaz nepošle, dokud neskončí předchozí.
    if (!latest || polling.current) return
    polling.current = true
    try {
      const analysis = await getAnalysis(projectId, latest.id)
      setFailures(0)
      setState((current) => ({ ...current, latest: analysis }))
      if (isActive(analysis)) return
      if (analysis.status === 'succeeded') onSucceeded()
      // Neúspěšná analýza se do limitu nepočítá – zbývající počet se mohl změnit.
      const status = await getAiStatus().catch(() => null)
      if (status) setState((current) => ({ ...current, status }))
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) {
        // Projekt mezitím někdo smazal (třeba v jiné kartě) – dál se ptát nemá smysl.
        setError(caught.message)
        setState((current) => ({ ...current, latest: null }))
      } else {
        setFailures((count) => count + 1)
      }
    } finally {
      polling.current = false
    }
  }, [projectId, latest, onSucceeded])
  usePolling(() => void poll(), POLL_INTERVAL_MS, active)

  async function start() {
    setStarting(true)
    setError(null)
    setFailures(0)
    try {
      const analysis = await startAnalysis(projectId)
      setState(({ status }) => ({ status: withOneUsed(status), latest: analysis }))
    } catch (caught) {
      // Server zná skutečný stav: limit mohl dojít jinde, nebo analýza už běží (spuštěná
      // v jiné kartě, případně se cestou ztratila jen odpověď). Běžící se začne sledovat.
      const fresh = await loadAnalysisState(projectId).catch(() => null)
      if (fresh) setState(fresh)
      if (fresh && isActive(fresh.latest)) return
      if (caught instanceof ApiError && caught.code === 'analysis_already_running' && fresh) {
        // Mezitím stihla skončit.
        onSucceeded()
        return
      }
      setError(formErrorMessage(caught))
    } finally {
      setStarting(false)
    }
  }

  return {
    ...state,
    active,
    starting,
    error,
    connectionLost: active && failures >= MAX_SILENT_FAILURES,
    start,
  }
}

/** Spuštěná analýza se do limitu počítá hned, server se kvůli tomu znovu neptáme. */
function withOneUsed(status: AiStatus): AiStatus {
  const { quota } = status
  return {
    ...status,
    quota: { ...quota, used: quota.used + 1, remaining: Math.max(quota.remaining - 1, 0) },
  }
}
