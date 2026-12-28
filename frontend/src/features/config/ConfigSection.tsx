import { useCallback, useEffect, useRef, useState } from 'react'

import { getAnalysis, type AiSummary, type AnalysisResult } from '../../api/ai'
import { getConfig, restoreConfig, type ProjectConfig } from '../../api/config'
import type { ProjectDetail } from '../../api/projects'
import { Alert } from '../../components/ui/Alert'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Skeleton } from '../../components/ui/Skeleton'
import { formErrorMessage } from '../auth/validation'
import { formatDateTime, formatRelative, shortSha } from '../projects/format'
import { RunPanel } from '../run/RunPanel'
import { useToast } from '../toast/useToast'
import { ConfigEditor } from './ConfigEditor'
import { ConfigView } from './ConfigView'

interface ConfigSectionProps {
  project: ProjectDetail
  /** Shrnutí poslední analýzy. Po nové analýze se konfigurace načte znovu. */
  summary: AiSummary
  /** Upravovat smí jen autor projektu. */
  canEdit: boolean
  /** Platí zase verze od AI – může být z novější analýzy, projekt se má načíst znovu. */
  onRestored: () => void
}

interface LoadedConfig {
  config: ProjectConfig
  result: AnalysisResult | null
}

async function loadConfig(
  projectId: string,
  withResult: boolean,
  signal: AbortSignal,
): Promise<LoadedConfig> {
  const config = await getConfig(projectId, signal)
  if (!withResult || !config.analysis_id) return { config, result: null }
  // Upozornění jsou jen doplněk – když se nenačtou, konfigurace se ukáže i bez nich.
  const analysis = await getAnalysis(projectId, config.analysis_id, signal).catch(() => null)
  return { config, result: analysis?.result ?? null }
}

/**
 * Spuštění projektu, jeho popis a soubory. Autor je může upravit nebo vrátit verzi od AI.
 */
export function ConfigSection({ project, summary, canEdit, onRestored }: ConfigSectionProps) {
  const projectId = project.id
  const { showToast } = useToast()
  const [loaded, setLoaded] = useState<LoadedConfig | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [attempt, setAttempt] = useState(0)
  const [editing, setEditing] = useState(false)
  const [confirmRestore, setConfirmRestore] = useState(false)
  const [restoring, setRestoring] = useState(false)
  const [restoreError, setRestoreError] = useState<string | null>(null)
  const editButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef(false)

  // Během úprav se nic nenačítá, rozepsaný text by se ztratil. Stará data zůstávají
  // zobrazená, dokud nepřijdou nová.
  useEffect(() => {
    if (editing) return
    const controller = new AbortController()
    loadConfig(projectId, canEdit, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return
        setLoaded(data)
        setError(null)
      })
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(caught)
      })
    return () => controller.abort()
  }, [projectId, canEdit, summary.created_at, editing, attempt])

  // Po zavření editoru i po návratu k verzi od AI zůstane fokus v sekci (tlačítko, které
  // akci spustilo, už na stránce být nemusí).
  useEffect(() => {
    if (editing || confirmRestore || !loaded || !returnFocus.current) return
    returnFocus.current = false
    editButton.current?.focus()
  }, [editing, confirmRestore, loaded])

  const closeEditor = useCallback(() => {
    returnFocus.current = true
    setEditing(false)
  }, [])

  function showConfig(config: ProjectConfig) {
    setLoaded((current) => ({ config, result: current?.result ?? null }))
  }

  async function restore() {
    setRestoring(true)
    setRestoreError(null)
    try {
      showConfig(await restoreConfig(projectId))
      onRestored()
      showToast('Platí poslední verze od AI.')
      returnFocus.current = true
    } catch (caught) {
      setRestoreError(formErrorMessage(caught))
    } finally {
      setRestoring(false)
      setConfirmRestore(false)
    }
  }

  const config = loaded?.config
  const newer = canEdit ? summary.newer_analysis : null
  return (
    <div className="flex flex-col gap-4">
      {config?.can_run && <RunPanel project={project} config={config} />}
      <Card as="section" aria-labelledby="konfigurace" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="konfigurace" className="font-semibold">
                Popis a konfigurace
              </h2>
              {config?.is_edited && <Badge variant="primary">Upraveno ručně</Badge>}
              {summary.is_outdated && <Badge>Pro jinou verzi kódu</Badge>}
            </div>
            {config && <Origin config={config} />}
          </div>
          {config && canEdit && !editing && (
            <div className="flex flex-wrap gap-2">
              {config.is_edited && !newer && (
                <Button variant="secondary" size="sm" onClick={() => setConfirmRestore(true)}>
                  Vrátit verzi od AI
                </Button>
              )}
              <Button
                ref={editButton}
                variant="secondary"
                size="sm"
                onClick={() => setEditing(true)}
              >
                Upravit
              </Button>
            </div>
          )}
        </div>

        {newer && config && !editing && (
          <Alert title="Je k dispozici novější verze od AI">
            <p>
              Vznikla {formatRelative(newer.created_at)}
              {newer.commit_sha && (
                <>
                  {' pro commit '}
                  <code>{shortSha(newer.commit_sha)}</code>
                </>
              )}
              . Dokud ji nepoužijete, platí vaše současná konfigurace.
            </p>
            <Button
              variant="secondary"
              size="sm"
              className="mt-2"
              onClick={() => setConfirmRestore(true)}
            >
              Použít novější verzi
            </Button>
          </Alert>
        )}
        {restoreError && <Alert variant="error">{restoreError}</Alert>}
        {!loaded && error === null && (
          <div role="status" className="flex flex-col gap-2">
            <span className="sr-only">Načítání konfigurace…</span>
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-40" />
          </div>
        )}
        {error !== null && !editing && (
          <>
            <Alert variant="error">
              {loaded && 'Zobrazená konfigurace nemusí být aktuální. '}
              {formErrorMessage(error)}
            </Alert>
            <Button
              variant="secondary"
              size="sm"
              className="self-start"
              onClick={() => {
                setError(null)
                setAttempt((value) => value + 1)
              }}
            >
              Načíst znovu
            </Button>
          </>
        )}
        {loaded &&
          (editing ? (
            <ConfigEditor
              projectId={projectId}
              config={loaded.config}
              onClose={closeEditor}
              onOutdated={() => {
                // Stará verze se už nesmí ukázat ani otevřít k úpravám.
                setLoaded(null)
                setError(null)
                closeEditor()
              }}
              onSaved={(saved) => {
                showConfig(saved)
                closeEditor()
                showToast('Konfigurace je uložená.')
              }}
            />
          ) : (
            <ConfigView
              config={loaded.config}
              technologies={summary.technologies}
              result={loaded.result}
            />
          ))}

        <ConfirmDialog
          open={confirmRestore}
          title={newer ? 'Použít novější verzi od AI?' : 'Vrátit verzi od AI?'}
          confirmLabel={newer ? 'Použít novější verzi' : 'Vrátit verzi od AI'}
          danger
          busy={restoring}
          onConfirm={() => void restore()}
          onCancel={() => setConfirmRestore(false)}
        >
          Vaše úpravy popisu a souborů se trvale zahodí.
        </ConfirmDialog>
      </Card>
    </div>
  )
}

/** Ze kterého commitu konfigurace je a kdy se naposledy změnila. */
function Origin({ config }: { config: ProjectConfig }) {
  return (
    <p className="text-fg-subtle text-xs">
      {config.commit_sha && (
        <>
          Pro commit <code>{shortSha(config.commit_sha)}</code>
          {' · '}
        </>
      )}
      <time dateTime={config.updated_at} title={formatDateTime(config.updated_at)}>
        {config.is_edited ? 'upraveno' : 'vytvořeno'} {formatRelative(config.updated_at)}
      </time>
    </p>
  )
}
