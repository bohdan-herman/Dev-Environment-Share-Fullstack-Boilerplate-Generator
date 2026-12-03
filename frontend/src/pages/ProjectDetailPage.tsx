import { useCallback, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { deleteProject, getProject, type KeyFileInfo, type ProjectDetail } from '../api/projects'
import { Reveal } from '../components/motion/Reveal'
import { Alert } from '../components/ui/Alert'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { buttonClasses } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { EmptyState } from '../components/ui/EmptyState'
import { Skeleton } from '../components/ui/Skeleton'
import { useAuth } from '../features/auth/useAuth'
import { formErrorMessage } from '../features/auth/validation'
import { CodeVersion } from '../features/projects/CodeVersion'
import { FileTree } from '../features/projects/FileTree'
import { formatDate, formatNumber, formatSize, licenseLabel } from '../features/projects/format'
import { StatusBadge } from '../features/projects/ProjectCard'
import { useToast } from '../features/toast/useToast'
import { useApiData } from '../hooks/useApiData'

const SKIPPED_LABELS: Record<NonNullable<KeyFileInfo['skipped']>, string> = {
  too_large: 'příliš velký',
  binary: 'binární soubor',
}

function KeyFiles({ files }: { files: KeyFileInfo[] }) {
  if (files.length === 0) {
    return (
      <p className="text-fg-subtle text-sm">V repozitáři jsme nenašli žádné klíčové soubory.</p>
    )
  }
  return (
    <ul className="divide-border border-border bg-surface-raised divide-y rounded-xl border">
      {files.map((file) => (
        <li key={file.path} className="flex items-center justify-between gap-4 px-4 py-2 text-sm">
          <code className="truncate">{file.path}</code>
          <span className="text-fg-subtle flex shrink-0 items-center gap-2 text-xs">
            {formatSize(file.size)}
            {file.truncated && <Badge>oříznuto</Badge>}
            {file.skipped && <Badge variant="danger">{SKIPPED_LABELS[file.skipped]}</Badge>}
          </span>
        </li>
      ))}
    </ul>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-fg-subtle text-xs">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  )
}

function ProjectView({ project: loaded }: { project: ProjectDetail }) {
  const { user } = useAuth()
  // Po aktualizaci z GitHubu se zobrazí nová data bez dalšího načítání stránky.
  const [project, setProject] = useState(loaded)
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const isOwner = user?.id === project.owner_id
  const files = project.file_tree.filter((item) => item.type === 'file').length
  const dirs = project.file_tree.length - files
  const closeDialog = useCallback(() => setConfirmOpen(false), [])

  async function handleDelete() {
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteProject(project.id)
      showToast(`Projekt ${project.full_name} byl smazán.`)
      navigate('/projects', { replace: true })
    } catch (error) {
      setDeleteError(formErrorMessage(error))
      setDeleting(false)
      setConfirmOpen(false)
    }
  }

  return (
    <article className="flex flex-col gap-8">
      <Reveal as="div" className="flex flex-col gap-3">
        <header className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-bold break-all">{project.full_name}</h1>
            <StatusBadge status={project.status} />
          </div>
          <p className="text-fg-muted">{project.description ?? 'Repozitář nemá popis.'}</p>
          <a
            href={project.repo_url}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonClasses('secondary', 'sm', 'self-start')}
          >
            Otevřít na GitHubu ↗
          </a>
        </header>
      </Reveal>

      <Reveal delay={0.08}>
        <Card as="section" aria-label="Údaje o repozitáři" className="p-5">
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Fact label="Jazyk" value={project.primary_language ?? 'neuveden'} />
            <Fact label="Licence" value={licenseLabel(project.license_spdx)} />
            <Fact label="Hvězdy" value={formatNumber(project.stars)} />
            <Fact label="Výchozí větev" value={project.default_branch} />
          </dl>
        </Card>
      </Reveal>

      <Reveal delay={0.11}>
        <CodeVersion project={project} canEdit={isOwner} onUpdated={setProject} />
      </Reveal>

      <Reveal as="section" delay={0.14} className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Klíčové soubory</h2>
        <KeyFiles files={project.key_files} />
      </Reveal>

      <Reveal as="section" delay={0.2} className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold">Struktura</h2>
          <p className="text-fg-subtle text-sm">
            {formatNumber(files)} souborů, {formatNumber(dirs)} složek
          </p>
        </div>
        {project.tree_truncated && (
          <Alert>Repozitář je velký, uložena je jen část struktury.</Alert>
        )}
        <FileTree items={project.file_tree} />
        <p className="text-fg-subtle text-sm">Přidáno {formatDate(project.created_at)}</p>
      </Reveal>

      {isOwner && (
        <section className="border-border flex flex-col gap-3 border-t pt-6">
          {deleteError && <Alert variant="error">{deleteError}</Alert>}
          <Button variant="danger" className="self-start" onClick={() => setConfirmOpen(true)}>
            Smazat projekt
          </Button>
        </section>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="Smazat projekt?"
        confirmLabel="Smazat"
        danger
        busy={deleting}
        onConfirm={handleDelete}
        onCancel={closeDialog}
      >
        Projekt <strong className="text-fg">{project.full_name}</strong> se trvale smaže. Repozitář
        na GitHubu zůstane beze změny.
      </ConfirmDialog>
    </article>
  )
}

function DetailSkeleton() {
  return (
    <div role="status" className="flex flex-col gap-6">
      <span className="sr-only">Načítání projektu…</span>
      <Skeleton className="h-8 w-1/2" />
      <Skeleton className="h-4 w-3/4" />
      <Skeleton className="h-20 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  )
}

export function ProjectDetailPage() {
  const { projectId = '' } = useParams()
  const load = useCallback((signal: AbortSignal) => getProject(projectId, signal), [projectId])
  const { data: project, error, loading } = useApiData(load)
  const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422)

  return (
    <main className="mx-auto flex max-w-4xl flex-col gap-6 px-4 py-10">
      <nav className="text-sm">
        <Link to="/projects" className="text-link hover:underline">
          ← Moje projekty
        </Link>
      </nav>
      {loading && <DetailSkeleton />}
      {notFound && (
        <EmptyState
          icon="🔍"
          title="Projekt nebyl nalezen"
          description="Možná byl smazán, nebo k němu nemáte přístup."
          action={
            <Link to="/projects" className={buttonClasses('primary')}>
              Zpět na moje projekty
            </Link>
          }
        />
      )}
      {error !== null && !notFound && <Alert variant="error">{formErrorMessage(error)}</Alert>}
      {project && <ProjectView project={project} />}
    </main>
  )
}
