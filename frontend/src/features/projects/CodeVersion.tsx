import { useEffect, useMemo, useRef, useState } from 'react'

import { listBranches, syncProject, type BranchInfo, type ProjectDetail } from '../../api/projects'
import { BranchIcon, ExternalIcon, RefreshIcon } from '../../components/icons'
import { Alert } from '../../components/ui/Alert'
import { Card } from '../../components/ui/Card'
import { Spinner } from '../../components/ui/Spinner'
import { cn } from '../../lib/cn'
import { formErrorMessage } from '../auth/validation'
import { useToast } from '../toast/useToast'
import { formatDateTime, formatRelative, initials, shortSha } from './format'

interface CodeVersionProps {
  project: ProjectDetail
  /** Aktualizovat a měnit větev smí jen autor projektu. */
  canEdit: boolean
  onUpdated: (project: ProjectDetail) => void
}

/**
 * Verze kódu, ze které je projekt načtený: sledovaná větev a její poslední commit.
 * Autor může projekt znovu načíst z GitHubu nebo přepnout větev.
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
    } catch (caught) {
      setError(formErrorMessage(caught))
    } finally {
      setSyncing(false)
    }
  }

  return (
    <Card as="section" aria-labelledby="verze-kodu" className="flex h-full flex-col gap-3 p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 id="verze-kodu" className="shrink-0 font-semibold">
          Verze kódu
        </h2>
        {/* Na úzkém displeji se zúží výběr větve (název se zkrátí), ne nadpis. */}
        <div className="flex min-w-0 items-center gap-2">
          {canEdit ? (
            <BranchPicker
              projectId={project.id}
              current={project.branch}
              isDefault={project.branch === project.default_branch}
              disabled={syncing}
              onSelect={(branch) => void sync(branch)}
            />
          ) : (
            <BranchChip
              branch={project.branch}
              isDefault={project.branch === project.default_branch}
            />
          )}
          {canEdit && (
            <button
              type="button"
              onClick={() => void sync()}
              disabled={syncing}
              aria-label="Aktualizovat"
              title="Načíst nejnovější commit z GitHubu"
              className="border-border text-fg-muted hover:text-fg hover:bg-surface grid size-9 shrink-0 place-items-center rounded-lg border transition-colors disabled:opacity-60"
            >
              <RefreshIcon className={cn('size-4', syncing && 'animate-spin')} />
            </button>
          )}
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {project.sync_error && !error && (
        <Alert variant="error" title="Automatická aktualizace selhala">
          {project.sync_error}
        </Alert>
      )}

      {project.commit_sha ? (
        <CommitCard project={project} />
      ) : (
        <p className="border-border text-fg-muted rounded-lg border border-dashed px-3 py-4 text-sm">
          Commit zatím není známý – načtěte projekt tlačítkem Aktualizovat.
        </p>
      )}

      <SyncStatus project={project} />
    </Card>
  )
}

function BranchChip({ branch, isDefault }: { branch: string; isDefault: boolean }) {
  return (
    <span className="border-border bg-surface inline-flex max-w-56 min-w-0 items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-sm">
      <BranchIcon className="text-fg-subtle size-4 shrink-0" />
      <code className="truncate">{branch}</code>
      {isDefault && <span className="text-fg-subtle text-xs">výchozí</span>}
    </span>
  )
}

/** Poslední commit: autor, zpráva, kdy a odkaz na GitHub. */
function CommitCard({ project }: { project: ProjectDetail }) {
  const sha = project.commit_sha!
  return (
    <div className="bg-surface flex gap-3 rounded-lg p-3">
      <span
        aria-hidden="true"
        className="from-primary to-accent text-on-primary grid size-9 shrink-0 place-items-center rounded-full bg-gradient-to-br text-xs font-bold"
      >
        {initials(project.commit_author)}
      </span>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="line-clamp-2 text-sm font-medium" title={project.commit_message ?? undefined}>
          {project.commit_message || 'Bez popisu'}
        </p>
        <p className="text-fg-subtle flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
          {project.commit_author && <span>{project.commit_author}</span>}
          {project.commit_date && (
            <>
              <span aria-hidden="true">·</span>
              <time dateTime={project.commit_date} title={formatDateTime(project.commit_date)}>
                {formatRelative(project.commit_date)}
              </time>
            </>
          )}
          <a
            href={project.commit_url ?? undefined}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Commit ${shortSha(sha)} na GitHubu`}
            className="border-border bg-surface-raised text-link hover:border-primary/50 ml-auto inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 font-mono"
          >
            {shortSha(sha)}
            <ExternalIcon className="size-3" />
          </a>
        </p>
      </div>
    </div>
  )
}

/** Kdy se projekt naposledy načetl a kdy proběhne další automatická kontrola. */
function SyncStatus({ project }: { project: ProjectDetail }) {
  const healthy = !project.sync_error
  return (
    <p className="text-fg-subtle mt-auto flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
      <span
        aria-hidden="true"
        className={cn('size-1.5 rounded-full', healthy ? 'bg-success' : 'bg-danger')}
      />
      <span title={formatDateTime(project.synced_at)}>
        Zkontrolováno {formatRelative(project.synced_at)}
      </span>
      {project.next_sync_at && (
        <>
          <span aria-hidden="true">·</span>
          <span title={formatDateTime(project.next_sync_at)}>
            {nextSyncLabel(project.next_sync_at)}
          </span>
        </>
      )}
    </p>
  )
}

function nextSyncLabel(iso: string): string {
  return new Date(iso).getTime() <= Date.now()
    ? 'Další automatická kontrola brzy'
    : `Další automatická kontrola ${formatRelative(iso)}`
}

interface BranchPickerProps {
  projectId: string
  current: string
  isDefault: boolean
  disabled: boolean
  onSelect: (branch: string) => void
}

/**
 * Tlačítko s názvem větve; po kliknutí se otevře seznam větví (načte se z GitHubu až teď,
 * šetří to limit požadavků). Výběrem se větev rovnou přepne.
 */
function BranchPicker({ projectId, current, isDefault, disabled, onSelect }: BranchPickerProps) {
  const container = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [branches, setBranches] = useState<BranchInfo[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')

  // Zavřít kliknutím mimo seznam nebo klávesou Escape.
  useEffect(() => {
    if (!open) return
    const onPointer = (event: MouseEvent) => {
      if (!container.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  async function toggle() {
    if (open) {
      setOpen(false)
      return
    }
    setOpen(true)
    setQuery('')
    if (branches !== null) return
    setError(null)
    try {
      setBranches(await listBranches(projectId))
    } catch (caught) {
      setError(formErrorMessage(caught))
    }
  }

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return (branches ?? []).filter((branch) => branch.name.toLowerCase().includes(needle))
  }, [branches, query])

  function select(branch: string) {
    setOpen(false)
    if (branch !== current) onSelect(branch)
  }

  return (
    <div ref={container} className="relative min-w-0">
      <button
        type="button"
        onClick={() => void toggle()}
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Změnit větev"
        title="Změnit větev"
        className="border-border bg-surface hover:border-primary/50 inline-flex w-full max-w-56 items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-sm transition-colors disabled:opacity-60"
      >
        <BranchIcon className="text-fg-subtle size-4 shrink-0" />
        <code className="truncate">{current}</code>
        {isDefault && <span className="text-fg-subtle text-xs">výchozí</span>}
        <svg viewBox="0 0 24 24" aria-hidden="true" className="text-fg-subtle size-3.5 shrink-0">
          <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth={2} />
        </svg>
      </button>

      {open && (
        <div className="border-border bg-surface-raised absolute top-full right-0 z-20 mt-2 flex w-72 max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-xl border shadow-xl">
          {branches === null && !error && (
            <p className="text-fg-muted flex items-center gap-2 px-3 py-3 text-sm">
              <Spinner size="sm" decorative />
              Načítám větve…
            </p>
          )}
          {error && (
            <p role="alert" className="text-danger px-3 py-3 text-sm">
              {error}
            </p>
          )}
          {branches !== null && (
            <>
              {branches.length > 6 && (
                <input
                  type="search"
                  aria-label="Hledat větev"
                  placeholder="Hledat větev…"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  className="border-border bg-surface border-b px-3 py-2 text-sm outline-none"
                  autoFocus
                />
              )}
              <ul role="listbox" aria-label="Větve" className="max-h-64 overflow-auto py-1">
                {filtered.map((branch) => (
                  <li key={branch.name} role="none">
                    <button
                      type="button"
                      role="option"
                      aria-selected={branch.name === current}
                      onClick={() => select(branch.name)}
                      className={cn(
                        'hover:bg-surface flex w-full items-center gap-2 px-3 py-2 text-left text-sm',
                        branch.name === current && 'text-link font-medium',
                      )}
                    >
                      <span aria-hidden="true" className="w-4 shrink-0">
                        {branch.name === current ? '✓' : ''}
                      </span>
                      <code className="truncate">{branch.name}</code>
                      {branch.is_default && (
                        <span className="text-fg-subtle ml-auto text-xs">výchozí</span>
                      )}
                    </button>
                  </li>
                ))}
                {filtered.length === 0 && (
                  <li role="none" className="text-fg-subtle px-3 py-2 text-sm">
                    Žádná větev neodpovídá.
                  </li>
                )}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  )
}
