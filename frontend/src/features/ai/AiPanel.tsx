import { useCallback } from 'react'

import type { AiSummary, AnalysisQuota, AnalysisSummary, ProjectType } from '../../api/ai'
import type { ProjectDetail } from '../../api/projects'
import { SparkIcon } from '../../components/icons'
import { Alert } from '../../components/ui/Alert'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Skeleton'
import { useApiData } from '../../hooks/useApiData'
import { formErrorMessage } from '../auth/validation'
import { formatDate, formatDateTime, formatRelative, shortSha } from '../projects/format'
import { loadAnalysisState, useAnalysis, type AnalysisState } from './useAnalysis'

const TYPE_LABELS: Record<ProjectType, string> = {
  nodejs: 'Node.js',
  react: 'React',
  python: 'Python',
  other: 'Jiný typ projektu',
}

interface AiPanelProps {
  project: ProjectDetail
  /** Analýza úspěšně skončila – projekt je potřeba načíst znovu. */
  onAnalysed: () => void
}

/** AI analýza projektu: spuštění, průběh, chyby a zbývající počet analýz. Jen pro autora. */
export function AiPanel({ project, onAnalysed }: AiPanelProps) {
  const load = useCallback(
    (signal: AbortSignal) => loadAnalysisState(project.id, signal),
    [project.id],
  )
  const { data, error, loading, reload } = useApiData(load)

  return (
    <Card as="section" aria-labelledby="ai-analyza" className="flex flex-col gap-3">
      {loading && (
        <div role="status" className="flex items-center gap-3">
          <PanelIcon />
          <div className="flex flex-1 flex-col gap-1.5">
            <Title />
            <span className="sr-only">Načítání stavu analýzy…</span>
            <Skeleton className="h-4 w-56 max-w-full" />
          </div>
        </div>
      )}
      {error !== null && (
        <>
          <Title />
          <Alert variant="error">{formErrorMessage(error)}</Alert>
          <Button variant="secondary" size="sm" className="self-start" onClick={reload}>
            Načíst znovu
          </Button>
        </>
      )}
      {data && <AnalysisControls project={project} initial={data} onAnalysed={onAnalysed} />}
    </Card>
  )
}

function AnalysisControls({
  project,
  initial,
  onAnalysed,
}: AiPanelProps & { initial: AnalysisState }) {
  const { status, latest, active, starting, error, connectionLost, start } = useAnalysis(
    project.id,
    initial,
    onAnalysed,
  )
  const { quota, available } = status
  const summary = project.ai_summary
  const isEmpty = project.file_tree.length === 0 && project.key_files.length === 0
  const failed = latest?.status === 'failed' && !hasNewerResult(summary, latest)
  const busy = active || starting

  // Novější výsledek pro aktuální kód už čeká na použití – další analýza není potřeba.
  const outdated = summary?.newer_analysis?.is_outdated ?? summary?.is_outdated ?? false

  // Proč teď analýzu nejde spustit (null = jde).
  let blocked: string | null = null
  if (!available) blocked = 'AI analýza není na tomto serveru zapnutá.'
  else if (isEmpty) blocked = 'Repozitář je prázdný, není co analyzovat.'
  else if (quota.remaining === 0) blocked = limitMessage(quota)

  return (
    <>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <PanelIcon />
        <div className="min-w-0 flex-1 basis-56">
          <div className="flex flex-wrap items-center gap-2">
            <Title />
            {summary && !busy && (
              <Badge variant="primary">{TYPE_LABELS[summary.project_type]}</Badge>
            )}
          </div>
          {/* Oblast zůstává na stránce celou dobu, aby čtečka obrazovky přečetla každou změnu. */}
          <p role="status" className="text-fg-muted text-sm">
            <StateText latest={latest} summary={summary} starting={starting} failed={failed} />
          </p>
        </div>
        {available && (
          <div className="flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-2 sm:w-auto">
            <RemainingAnalyses quota={quota} />
            <Button
              size="sm"
              variant={summary && !failed && !outdated ? 'secondary' : 'primary'}
              loading={busy}
              disabled={blocked !== null}
              onClick={() => void start()}
            >
              {buttonLabel({ busy, failed, analysed: summary !== null })}
            </Button>
          </div>
        )}
      </div>

      {active && (
        <div
          role="progressbar"
          aria-label="Průběh AI analýzy"
          className="bg-border h-1 overflow-hidden rounded-full"
        >
          <div className="from-primary to-accent animate-progress h-full w-1/3 rounded-full bg-gradient-to-r" />
        </div>
      )}
      {connectionLost && (
        <Alert>Spojení se serverem vypadlo, zkoušíme to dál. Analýza na serveru pokračuje.</Alert>
      )}
      {error && !busy && <Alert variant="error">{error}</Alert>}
      {failed && !busy && !error && (
        <Alert variant="error" title="Analýza se nepovedla">
          {latest.error?.message ?? 'Něco se pokazilo.'}
          {quota.remaining > 0 && ' Neúspěšná analýza se do limitu nepočítá.'}
        </Alert>
      )}
      {summary && outdated && !busy && (
        <Alert title="Konfigurace neodpovídá aktuálnímu kódu">
          {versionChange(summary, project)}
          {!blocked &&
            ' Pro aktuální kód spusťte novou analýzu. Ručně upravenou konfiguraci sama nepřepíše.'}
        </Alert>
      )}
      {blocked && !busy && !error && <Alert>{blocked}</Alert>}
    </>
  )
}

function Title() {
  return (
    <h2 id="ai-analyza" className="font-semibold">
      AI analýza
    </h2>
  )
}

function PanelIcon() {
  return (
    <span className="bg-primary/10 text-link grid size-10 shrink-0 place-items-center rounded-lg">
      <SparkIcon className="size-5" />
    </span>
  )
}

/** Po neúspěchu se analýza povedla jinde, třeba v jiné kartě prohlížeče. */
function hasNewerResult(summary: AiSummary | null, latest: AnalysisSummary): boolean {
  const result = summary?.newer_analysis ?? summary
  return result != null && Date.parse(result.created_at) > Date.parse(latest.created_at)
}

/** Server omezuje i počet neúspěšných pokusů, proto může být limit u konce dřív. */
function limitMessage(quota: AnalysisQuota): string {
  const reason =
    quota.used >= quota.limit
      ? 'Limit analýz na tento měsíc je vyčerpaný.'
      : 'Tento měsíc už bylo příliš mnoho neúspěšných analýz.'
  return `${reason} Další půjde spustit od ${formatDate(quota.resets_at)}.`
}

/** Kterou verzi kódu AI viděla naposledy a na které je projekt teď. */
function versionChange(summary: AiSummary, project: ProjectDetail): string {
  const analysed = (summary.newer_analysis ?? summary).commit_sha
  const current = project.commit_sha
    ? `commitu ${shortSha(project.commit_sha)} ve větvi ${project.branch}`
    : 'jiném commitu'
  return analysed
    ? `AI naposledy analyzovala commit ${shortSha(analysed)}, projekt je teď na ${current}.`
    : `Projekt je teď na ${current}.`
}

function buttonLabel(state: { busy: boolean; failed: boolean; analysed: boolean }): string {
  if (state.busy) return 'Analyzuji…'
  if (state.failed) return 'Zkusit znovu'
  return state.analysed ? 'Analyzovat znovu' : 'Analyzovat'
}

function StateText({
  latest,
  summary,
  starting,
  failed,
}: {
  latest: AnalysisSummary | null
  summary: AiSummary | null
  starting: boolean
  failed: boolean
}) {
  if (starting) return 'Spouštím analýzu…'
  if (latest?.status === 'pending') return 'Analýza čeká, až na ni přijde řada…'
  if (latest?.status === 'running') {
    return 'AI prochází repozitář a připravuje konfiguraci. Stránku můžete zavřít, analýza poběží dál.'
  }
  if (summary) {
    const result = summary.newer_analysis ?? summary
    return (
      <>
        {failed ? 'Platí předchozí výsledek' : 'Analýza je hotová'}
        {' · '}
        <time dateTime={result.created_at} title={formatDateTime(result.created_at)}>
          {formatRelative(result.created_at)}
        </time>
        {result.commit_sha && (
          <>
            {' · commit '}
            <code>{shortSha(result.commit_sha)}</code>
          </>
        )}
      </>
    )
  }
  if (latest?.status === 'succeeded') return 'Analýza je hotová.'
  return 'AI pozná technologie projektu a připraví konfiguraci pro spuštění v Dockeru.'
}

/** Kolik analýz uživateli tento měsíc zbývá. */
function RemainingAnalyses({ quota }: { quota: AnalysisQuota }) {
  return (
    <p
      className={quota.remaining === 0 ? 'text-danger text-xs' : 'text-fg-subtle text-xs'}
      title={`Limit se obnoví ${formatDate(quota.resets_at)}.`}
    >
      Zbývá analýz: {quota.remaining} z {quota.limit}
    </p>
  )
}
