import { useCallback, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { deleteProject, getProject, type KeyFileInfo, type ProjectDetail } from '../api/projects'
import { formErrorMessage } from '../features/auth/validation'
import { useAuth } from '../features/auth/useAuth'
import { formatDate, formatNumber, formatSize, licenseLabel } from '../features/projects/format'
import { useApiData } from '../hooks/useApiData'

const SKIPPED_LABELS: Record<NonNullable<KeyFileInfo['skipped']>, string> = {
  too_large: 'příliš velký',
  binary: 'binární soubor',
}

function KeyFiles({ files }: { files: KeyFileInfo[] }) {
  if (files.length === 0) {
    return (
      <p className="text-sm text-slate-500">V repozitáři jsme nenašli žádné klíčové soubory.</p>
    )
  }
  return (
    <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200">
      {files.map((file) => (
        <li key={file.path} className="flex items-center justify-between gap-4 px-4 py-2 text-sm">
          <code className="truncate">{file.path}</code>
          <span className="shrink-0 text-xs text-slate-500">
            {formatSize(file.size)}
            {file.truncated && ' · oříznuto'}
            {file.skipped && ` · ${SKIPPED_LABELS[file.skipped]}`}
          </span>
        </li>
      ))}
    </ul>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  )
}

function ProjectView({ project }: { project: ProjectDetail }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const isOwner = user?.id === project.owner_id
  const files = project.file_tree.filter((item) => item.type === 'file').length
  const dirs = project.file_tree.length - files

  async function handleDelete() {
    // Hezčí potvrzovací dialog přibude s novým designem (etapa 27).
    if (!window.confirm(`Opravdu smazat projekt ${project.full_name}?`)) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteProject(project.id)
      navigate('/projects', { replace: true })
    } catch (error) {
      setDeleteError(formErrorMessage(error))
      setDeleting(false)
    }
  }

  return (
    <article className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold break-words">{project.full_name}</h1>
        {project.description && <p className="text-slate-600">{project.description}</p>}
        <a
          href={project.repo_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm text-blue-600 hover:underline"
        >
          Otevřít na GitHubu ↗
        </a>
      </header>

      <dl className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 p-4 sm:grid-cols-4">
        <Fact label="Jazyk" value={project.primary_language ?? 'neuveden'} />
        <Fact label="Licence" value={licenseLabel(project.license_spdx)} />
        <Fact label="Hvězdy" value={formatNumber(project.stars)} />
        <Fact label="Větev" value={project.default_branch} />
      </dl>

      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">Klíčové soubory</h2>
        <KeyFiles files={project.key_files} />
      </section>

      <section className="flex flex-col gap-1 text-sm text-slate-600">
        <h2 className="text-lg font-semibold text-slate-900">Struktura</h2>
        <p>
          {formatNumber(files)} souborů, {formatNumber(dirs)} složek
          {project.tree_truncated && ' (repozitář je velký, uložena je jen část struktury)'}
        </p>
        <p>Přidáno {formatDate(project.created_at)}</p>
      </section>

      {isOwner && (
        <section className="flex flex-col gap-2 border-t border-slate-200 pt-6">
          {deleteError && (
            <p role="alert" className="text-sm text-red-700">
              {deleteError}
            </p>
          )}
          <button
            type="button"
            onClick={handleDelete}
            disabled={deleting}
            className="self-start rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-60"
          >
            {deleting ? 'Mažu…' : 'Smazat projekt'}
          </button>
        </section>
      )}
    </article>
  )
}

export function ProjectDetailPage() {
  const { projectId = '' } = useParams()
  const load = useCallback((signal: AbortSignal) => getProject(projectId, signal), [projectId])
  const { data: project, error, loading } = useApiData(load)
  const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422)

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-12">
      <nav className="text-sm">
        <Link to="/projects" className="text-blue-600 hover:underline">
          ← Moje projekty
        </Link>
      </nav>
      {loading && <p role="status">Načítání projektu…</p>}
      {notFound && (
        <p role="alert" className="text-slate-600">
          Projekt nebyl nalezen. Možná byl smazán.
        </p>
      )}
      {error !== null && !notFound && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {formErrorMessage(error)}
        </p>
      )}
      {project && <ProjectView project={project} />}
    </main>
  )
}
