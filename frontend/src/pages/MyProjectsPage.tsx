import { useCallback } from 'react'
import { Link } from 'react-router'

import { listMyProjects } from '../api/projects'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { buttonClasses } from '../components/ui/buttonStyles'
import { EmptyState } from '../components/ui/EmptyState'
import { formErrorMessage } from '../features/auth/validation'
import { ProjectCard, ProjectCardSkeletons } from '../features/projects/ProjectCard'
import { useApiData } from '../hooks/useApiData'

export function MyProjectsPage() {
  const load = useCallback((signal: AbortSignal) => listMyProjects(signal), [])
  const { data: projects, error, loading, reload } = useApiData(load)

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Moje projekty</h1>
          {projects && projects.length > 0 && (
            <p className="text-fg-subtle text-sm">Počet projektů: {projects.length}</p>
          )}
        </div>
        <Link to="/projects/new" className={buttonClasses('primary')}>
          + Přidat projekt
        </Link>
      </div>

      {loading && <ProjectCardSkeletons />}

      {error !== null && (
        <Alert variant="error" title="Projekty se nepodařilo načíst">
          <p>{formErrorMessage(error)}</p>
          <Button variant="secondary" size="sm" className="mt-2" onClick={reload}>
            Zkusit znovu
          </Button>
        </Alert>
      )}

      {projects && projects.length === 0 && (
        <EmptyState
          icon="📦"
          title="Zatím nemáte žádný projekt"
          description="Přidejte první projekt odkazem na veřejný repozitář na GitHubu."
          action={
            <Link to="/projects/new" className={buttonClasses('primary')}>
              Přidat první projekt
            </Link>
          }
        />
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
