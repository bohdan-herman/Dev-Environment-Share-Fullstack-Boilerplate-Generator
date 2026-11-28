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
        className="border-border hover:border-primary block rounded-xl border p-4 hover:shadow-sm"
      >
        <h2 className="font-semibold">{project.full_name}</h2>
        {project.description && (
          <p className="text-fg-muted mt-1 line-clamp-2 text-sm">{project.description}</p>
        )}
        <p className="text-fg-subtle mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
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
        <Link to="/" className="text-link hover:underline">
          ← Úvod
        </Link>
      </nav>
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">Moje projekty</h1>
        <Link
          to="/projects/new"
          className="bg-primary text-on-primary hover:bg-primary-hover rounded-lg px-4 py-2 text-sm font-medium"
        >
          Přidat projekt
        </Link>
      </header>

      {loading && <p role="status">Načítání projektů…</p>}
      {error !== null && (
        <p role="alert" className="bg-danger-bg text-danger rounded-lg px-3 py-2 text-sm">
          {formErrorMessage(error)}
        </p>
      )}
      {projects && projects.length === 0 && (
        <p className="border-border text-fg-muted rounded-xl border border-dashed p-8 text-center">
          Zatím nemáte žádný projekt.{' '}
          <Link to="/projects/new" className="text-link font-medium hover:underline">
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
