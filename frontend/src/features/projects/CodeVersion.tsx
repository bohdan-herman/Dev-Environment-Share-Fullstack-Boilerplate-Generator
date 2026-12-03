import { useId, useState, type FormEvent } from 'react'

import { listBranches, syncProject, type BranchInfo, type ProjectDetail } from '../../api/projects'
import { ClockIcon, RefreshIcon } from '../../components/icons'
import { Alert } from '../../components/ui/Alert'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formErrorMessage } from '../auth/validation'
import { useToast } from '../toast/useToast'
import { formatDateTime, shortSha } from './format'

interface CodeVersionProps {
  project: ProjectDetail
  /** Aktualizovat a měnit větev smí jen autor projektu. */
  canEdit: boolean
  onUpdated: (project: ProjectDetail) => void
}

/**
 * Verze kódu, ze které je projekt načtený: sledovaná větev a její commit.
 * Autor může projekt znovu načíst z GitHubu (Aktualizovat) nebo přepnout větev.
 */
export function CodeVersion({ project, canEdit, onUpdated }: CodeVersionProps) {
  const { showToast } = useToast()
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function sync(branch?: string) {
    setSyncing(true)
    setError(null)
    try {
      const result = await syncProject(project.id, branch)
      onUpdated(result.project)
      const sha = result.project.commit_sha
      if (branch && branch !== project.branch) {
        showToast(`Projekt teď sleduje větev ${result.project.branch}.`)
      } else if (result.changed && sha) {
        showToast(`Načtena nová verze – commit ${shortSha(sha)}.`)
      } else {
        showToast('Projekt je aktuální.', 'info')
      }
      return true
    } catch (caught) {
      setError(formErrorMessage(caught))
      return false
    } finally {
      setSyncing(false)
    }
  }

  return (
    <Card as="section" aria-labelledby="verze-kodu" className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="verze-kodu" className="font-semibold">
          Verze kódu
        </h2>
        {canEdit && (
          <Button variant="secondary" size="sm" loading={syncing} onClick={() => void sync()}>
            {!syncing && <RefreshIcon className="size-4" />}
            {syncing ? 'Aktualizuji…' : 'Aktualizovat'}
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {project.sync_error && !error && (
        <Alert variant="error" title="Automatická aktualizace selhala">
          {project.sync_error}
        </Alert>
      )}

      <dl className="grid gap-3">
        <div>
          <dt className="text-fg-subtle text-xs">Větev</dt>
          <dd className="flex flex-wrap items-center gap-2 font-medium">
            <code>{project.branch}</code>
            {project.branch === project.default_branch && <Badge>výchozí</Badge>}
          </dd>
        </div>
        <div className="min-w-0">
          <dt className="text-fg-subtle text-xs">Poslední commit</dt>
          <dd>
            {project.commit_sha ? (
              <CommitLine project={project} />
            ) : (
              <span className="text-fg-muted text-sm">
                Commit zatím není známý – načtěte projekt tlačítkem Aktualizovat.
              </span>
            )}
          </dd>
        </div>
      </dl>

      <div className="border-border flex flex-wrap items-center justify-between gap-3 border-t pt-3">
        <div className="text-fg-subtle flex flex-col gap-0.5 text-xs">
          <p>Načteno z GitHubu {formatDateTime(project.synced_at)}</p>
          {project.next_sync_at && (
            <p className="flex items-center gap-1">
              <ClockIcon className="size-3.5" />
              {nextSyncLabel(project.next_sync_at)}
            </p>
          )}
        </div>
        {canEdit && (
          <BranchSwitcher
            projectId={project.id}
            current={project.branch}
            disabled={syncing}
            onSwitch={sync}
          />
        )}
      </div>
    </Card>
  )
}

/** Text k příští automatické aktualizaci (ta probíhá na serveru podle plánu). */
function nextSyncLabel(iso: string): string {
  return new Date(iso).getTime() <= Date.now()
    ? 'Automatická kontrola proběhne v nejbližších minutách'
    : `Další automatická kontrola ${formatDateTime(iso)}`
}

function CommitLine({ project }: { project: ProjectDetail }) {
  const sha = project.commit_sha!
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex min-w-0 items-center gap-2">
        <a
          href={project.commit_url ?? undefined}
          target="_blank"
          rel="noopener noreferrer"
          className="text-link shrink-0 font-mono text-sm hover:underline"
          aria-label={`Commit ${shortSha(sha)} na GitHubu`}
        >
          {shortSha(sha)}
        </a>
        <span className="truncate font-medium" title={project.commit_message ?? undefined}>
          {project.commit_message || 'Bez popisu'}
        </span>
      </div>
      <p className="text-fg-subtle text-xs">
        {[project.commit_author, project.commit_date && formatDateTime(project.commit_date)]
          .filter(Boolean)
          .join(' · ')}
      </p>
    </div>
  )
}

interface BranchSwitcherProps {
  projectId: string
  current: string
  disabled: boolean
  onSwitch: (branch: string) => Promise<boolean>
}

/** Výběr jiné větve. Seznam větví se načte z GitHubu až na vyžádání (šetří limit požadavků). */
function BranchSwitcher({ projectId, current, disabled, onSwitch }: BranchSwitcherProps) {
  const selectId = useId()
  const [branches, setBranches] = useState<BranchInfo[] | null>(null)
  const [selected, setSelected] = useState(current)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function open() {
    setLoading(true)
    setError(null)
    try {
      const list = await listBranches(projectId)
      setBranches(list)
      setSelected(current)
    } catch (caught) {
      setError(formErrorMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selected === current) {
      setBranches(null)
      return
    }
    if (await onSwitch(selected)) setBranches(null)
  }

  if (branches === null) {
    return (
      <div className="flex flex-col items-end gap-1">
        <Button variant="ghost" size="sm" loading={loading} disabled={disabled} onClick={open}>
          {loading ? 'Načítám větve…' : 'Změnit větev'}
        </Button>
        {error && (
          <p role="alert" className="text-danger text-xs">
            {error}
          </p>
        )}
      </div>
    )
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <label htmlFor={selectId} className="text-fg-muted text-sm">
        Větev
      </label>
      <select
        id={selectId}
        value={selected}
        onChange={(event) => setSelected(event.target.value)}
        disabled={disabled}
        className="border-border bg-surface-raised rounded-lg border px-2 py-1.5 text-sm"
      >
        {branches.map((branch) => (
          <option key={branch.name} value={branch.name}>
            {branch.name}
            {branch.is_default ? ' (výchozí)' : ''}
          </option>
        ))}
      </select>
      <Button type="submit" size="sm" loading={disabled}>
        Přepnout
      </Button>
      <Button variant="ghost" size="sm" disabled={disabled} onClick={() => setBranches(null)}>
        Zrušit
      </Button>
    </form>
  )
}
