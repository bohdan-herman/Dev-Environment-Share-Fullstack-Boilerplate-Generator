import { useCallback } from 'react'
import { Link } from 'react-router'

import { listMyProjects, type ProjectSummary } from '../api/projects'
import { formErrorMessage } from '../features/auth/validation'
import { formatNumber, licenseLabel } from '../features/projects/format'
import { useApiData } from '../hooks/useApiData'

function ProjectCard({ project }: { project: ProjectSummary }) {
  return (
    <li>
      <Link
        to={`/projects/${project.id}`}
        className="block rounded-xl border border-slate-200 p-4 hover:border-blue-400 hover:shadow-sm"
      >
        <h2 className="font-semibold">{project.full_name}</h2>
        {project.description && (
          <p className="mt-1 line-clamp-2 text-sm text-slate-600">{project.description}</p>
        )}
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          {project.primary_language && <span>{project.primary_language}</span>}
          <span>{licenseLabel(project.license_spdx)}</span>
          <span>★ {formatNumber(project.stars)}</span>
        </p>
      </Link>
    </li>
  )
}

export function MyProjectsPage() {
  const load = useCallback((signal: AbortSignal) => listMyProjects(signal), [])
  const { data: projects, error, loading } = useApiData(load)

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-12">
      <nav className="text-sm">
        <Link to="/" className="text-blue-600 hover:underline">
          ← Úvod
        </Link>
      </nav>
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">Moje projekty</h1>
        <Link
          to="/projects/new"
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          Přidat projekt
        </Link>
      </header>

      {loading && <p role="status">Načítání projektů…</p>}
      {error !== null && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {formErrorMessage(error)}
        </p>
      )}
      {projects && projects.length === 0 && (
        <p className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-slate-600">
          Zatím nemáte žádný projekt.{' '}
          <Link to="/projects/new" className="font-medium text-blue-600 hover:underline">
            Přidejte první
          </Link>{' '}
          odkazem na repozitář.
        </p>
      )}
      {projects && projects.length > 0 && (
        <ul aria-label="Seznam projektů" className="grid gap-3 sm:grid-cols-2">
          {projects.map((project) => (
            <ProjectCard key={project.id} project={project} />
          ))}
        </ul>
      )}
    </main>
  )
}
