import { useCallback, useRef, useState, type JSX, type ReactNode, type SVGProps } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { deleteProject, getProject, type KeyFileInfo, type ProjectDetail } from '../api/projects'
import {
  BranchIcon,
  CodeIcon,
  ExternalIcon,
  FileIcon,
  ScaleIcon,
  StarIcon,
  TrashIcon,
  TreeIcon,
} from '../components/icons'
import { Reveal } from '../components/motion/Reveal'
import { Alert } from '../components/ui/Alert'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { buttonClasses } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { EmptyState } from '../components/ui/EmptyState'
import { Skeleton } from '../components/ui/Skeleton'
import { AiPanel } from '../features/ai/AiPanel'
import { useAuth } from '../features/auth/useAuth'
import { ConfigSection } from '../features/config/ConfigSection'
import { cn } from '../lib/cn'
import { formErrorMessage } from '../features/auth/validation'
import { CodeVersion } from '../features/projects/CodeVersion'
import { FileTree } from '../features/projects/FileTree'
import { formatDate, formatNumber, formatSize, licenseLabel } from '../features/projects/format'
import { StatusBadge } from '../features/projects/ProjectCard'
import { useToast } from '../features/toast/useToast'
import { useApiData } from '../hooks/useApiData'
import { usePolling } from '../hooks/usePolling'

const SKIPPED_LABELS: Record<NonNullable<KeyFileInfo['skipped']>, string> = {
  too_large: 'příliš velký',
  binary: 'binární soubor',
}

function KeyFiles({ files }: { files: KeyFileInfo[] }) {
  if (files.length === 0) {
    return (
      <p className="text-fg-subtle px-4 py-3 text-sm">
        V repozitáři jsme nenašli žádné klíčové soubory.
      </p>
    )
  }
  return (
    <ul className="divide-border divide-y">
      {files.map((file) => (
        <li key={file.path} className="flex items-center justify-between gap-4 px-4 py-2 text-sm">
          <code className="flex min-w-0 items-center gap-2">
            <FileIcon className="text-fg-subtle size-4 shrink-0" />
            <span className="truncate">{file.path}</span>
          </code>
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

function StatTile({
  icon: Icon,
  label,
  value,
}: {
  icon: (props: SVGProps<SVGSVGElement>) => JSX.Element
  label: string
  value: string
}) {
  return (
    <div className="border-border bg-surface-raised/80 flex min-w-0 items-center gap-3 rounded-xl border px-3 py-3 backdrop-blur-sm sm:px-4">
      <span className="bg-primary/10 text-link grid size-9 shrink-0 place-items-center rounded-lg sm:size-10">
        <Icon className="size-5" />
      </span>
      <div className="min-w-0">
        <dt className="text-fg-subtle truncate text-xs">{label}</dt>
        <dd className="truncate text-base font-semibold sm:text-lg" title={value}>
          {value}
        </dd>
      </div>
    </div>
  )
}

/** Panel dashboardu: nadpis s ikonou nahoře, obsah se posouvá uvnitř. */
function Panel({
  title,
  icon: Icon,
  aside,
  children,
  className,
}: {
  title: string
  icon: (props: SVGProps<SVGSVGElement>) => JSX.Element
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <Card as="section" aria-label={title} className={cn('flex min-h-0 flex-col p-0!', className)}>
      <div className="border-border flex items-center justify-between gap-2 border-b px-4 py-3">
        <h2 className="flex items-center gap-2 font-semibold">
          <Icon className="text-fg-subtle size-4" />
          {title}
        </h2>
        {aside}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">{children}</div>
    </Card>
  )
}

function ProjectView({ project: loaded }: { project: ProjectDetail }) {
  const { user } = useAuth()
  // Po aktualizaci z GitHubu se zobrazí nová data bez dalšího načítání stránky.
  const [project, setProject] = useState(loaded)

  // Server projekt automaticky aktualizuje (s připojeným GitHubem každé 2 minuty) –
  // stránka si nová data jednou za minutu načte sama, nový commit se ukáže bez obnovení.
  const [stale, setStale] = useState(false)
  const lastRequest = useRef(0)
  const refresh = useCallback(() => {
    const request = ++lastRequest.current
    getProject(project.id)
      .then((fresh) => {
        // Opožděná starší odpověď nesmí přepsat novější data.
        if (request !== lastRequest.current) return
        setProject(fresh)
        setStale(false)
      })
      .catch(() => {
        // Výpadek sítě nevadí – zkusí se to při dalším tiknutí.
      })
  }, [project.id])
  // Po analýze nebo obnovení konfigurace jsou data na stránce určitě stará. Dokud se
  // nenačtou nová, zkouší se to častěji, i když se projekt automaticky neaktualizuje.
  const reload = useCallback(() => {
    setStale(true)
    refresh()
  }, [refresh])
  usePolling(refresh, stale ? 5_000 : 60_000, stale || project.next_sync_at !== null)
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
    <article className="flex flex-col gap-4">
      <Reveal as="div">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-4">
            <span
              aria-hidden="true"
              className="from-primary to-accent text-on-primary grid size-12 shrink-0 place-items-center rounded-xl bg-gradient-to-br text-lg font-bold shadow-[0_10px_30px_-12px_var(--app-glow)]"
            >
              {project.repo_name.slice(0, 2).toUpperCase()}
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-xl font-bold break-all sm:text-2xl">{project.full_name}</h1>
                <StatusBadge status={project.status} />
              </div>
              <p className="text-fg-muted line-clamp-1 text-sm" title={project.description ?? ''}>
                {project.description ?? 'Repozitář nemá popis.'}
                <span className="text-fg-subtle"> · Přidáno {formatDate(project.created_at)}</span>
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <a
              href={project.repo_url}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClasses('secondary', 'sm')}
            >
              <ExternalIcon className="size-4" />
              Otevřít na GitHubu
            </a>
            {isOwner && (
              <Button variant="danger" size="sm" onClick={() => setConfirmOpen(true)}>
                <TrashIcon className="size-4" />
                Smazat projekt
              </Button>
            )}
          </div>
        </header>
        {deleteError && (
          <Alert variant="error" className="mt-3">
            {deleteError}
          </Alert>
        )}
      </Reveal>

      <Reveal delay={0.05}>
        <section aria-label="Údaje o repozitáři">
          <dl className="grid grid-cols-2 gap-2 sm:gap-3 md:grid-cols-4">
            <StatTile
              icon={CodeIcon}
              label="Jazyk"
              value={project.primary_language ?? 'neuveden'}
            />
            <StatTile icon={ScaleIcon} label="Licence" value={licenseLabel(project.license_spdx)} />
            <StatTile icon={StarIcon} label="Hvězdy" value={formatNumber(project.stars)} />
            <StatTile icon={BranchIcon} label="Výchozí větev" value={project.default_branch} />
          </dl>
        </section>
      </Reveal>

      {isOwner && (
        <Reveal delay={0.08}>
          <AiPanel project={project} onAnalysed={reload} />
        </Reveal>
      )}

      {project.ai_summary && (
        <Reveal delay={0.09}>
          <ConfigSection
            project={project}
            summary={project.ai_summary}
            canEdit={isOwner}
            onRestored={reload}
          />
        </Reveal>
      )}

      {/* Na širokých obrazovkách vyplní zbytek okna (nejméně 28 rem); panely se posouvají uvnitř.
          Na tabletu stojí verze kódu a klíčové soubory vedle sebe, struktura pod nimi. */}
      <div className="grid grid-cols-1 gap-4 lg:h-[calc(100dvh-24rem)] lg:min-h-112 lg:grid-cols-12">
        <div className="grid min-h-0 min-w-0 grid-cols-1 gap-4 md:grid-cols-2 lg:col-span-5 lg:flex lg:flex-col">
          {/* Nad ostatními panely – seznam větví z karty se překrývá přes panel pod ní. */}
          <Reveal delay={0.1} className="relative z-20">
            <CodeVersion project={project} canEdit={isOwner} onUpdated={setProject} />
          </Reveal>
          <Reveal delay={0.15} className="flex min-h-0 flex-1 flex-col">
            <Panel
              title="Klíčové soubory"
              icon={FileIcon}
              aside={<span className="text-fg-subtle text-xs">{project.key_files.length}</span>}
              className="max-h-80 flex-1 lg:max-h-none"
            >
              <KeyFiles files={project.key_files} />
            </Panel>
          </Reveal>
        </div>

        <Reveal delay={0.2} className="flex min-h-0 min-w-0 flex-col lg:col-span-7">
          <Panel
            title="Struktura"
            icon={TreeIcon}
            aside={
              <span className="text-fg-subtle text-xs">
                {formatNumber(files)} souborů, {formatNumber(dirs)} složek
              </span>
            }
            className="max-h-[28rem] flex-1 lg:max-h-none"
          >
            {project.tree_truncated && (
              <Alert className="m-3">Repozitář je velký, uložena je jen část struktury.</Alert>
            )}
            <FileTree items={project.file_tree} className="p-3" />
          </Panel>
        </Reveal>
      </div>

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
    <div role="status" className="flex flex-col gap-4">
      <span className="sr-only">Načítání projektu…</span>
      <Skeleton className="h-12 w-1/2" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[1, 2, 3, 4].map((item) => (
          <Skeleton key={item} className="h-16" />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-12">
        <Skeleton className="h-64 lg:col-span-5" />
        <Skeleton className="h-64 lg:col-span-7" />
      </div>
    </div>
  )
}

export function ProjectDetailPage() {
  const { projectId = '' } = useParams()
  const load = useCallback((signal: AbortSignal) => getProject(projectId, signal), [projectId])
  const { data: project, error, loading } = useApiData(load)
  const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422)

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-5">
      <nav className="text-sm">
        <Link to="/projects" className="text-link -my-1 inline-block py-1 hover:underline">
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
