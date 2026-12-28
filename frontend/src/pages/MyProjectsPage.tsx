import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { listMyProjects, type MyProject } from '../api/projects'
import { ArrowRightIcon } from '../components/icons'
import { Reveal, Stagger } from '../components/motion/Reveal'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { buttonClasses } from '../components/ui/buttonStyles'
import { EmptyState } from '../components/ui/EmptyState'
import { formErrorMessage } from '../features/auth/validation'
import { ProjectCard, ProjectCardSkeletons } from '../features/projects/ProjectCard'
import { QuotaMeter } from '../features/projects/QuotaMeter'
import { useProjectQuota } from '../features/projects/useProjectQuota'
import { useApiData } from '../hooks/useApiData'
import { usePolling } from '../hooks/usePolling'

/** Seznam projektů. Dokud některou analýzu AI počítá, stav karet se sám obnovuje. */
function ProjectList({ loaded }: { loaded: MyProject[] }) {
  const [projects, setProjects] = useState(loaded)
  const refresh = useCallback(() => {
    listMyProjects()
      .then(setProjects)
      .catch(() => {
        // Výpadek sítě nevadí – zkusí se to při dalším tiknutí.
      })
  }, [])
  usePolling(
    refresh,
    5_000,
    projects.some((project) => project.ai_state === 'running'),
  )

  return (
    <Stagger
      as="ul"
      aria-label="Seznam projektů"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      {projects.map((project) => (
        <ProjectCard key={project.id} project={project} />
      ))}
    </Stagger>
  )
}

export function MyProjectsPage() {
  const load = useCallback((signal: AbortSignal) => listMyProjects(signal), [])
  const { data: projects, error, loading, reload } = useApiData(load)
  const quota = useProjectQuota()
  const full = quota !== null && quota.remaining === 0

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8 sm:gap-8 sm:py-12">
      <Reveal className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-3xl font-bold">Moje projekty</h1>
          {quota ? (
            <QuotaMeter quota={quota} />
          ) : (
            projects &&
            projects.length > 0 && (
              <p className="text-fg-subtle text-sm">Počet projektů: {projects.length}</p>
            )
          )}
        </div>
        {full ? (
          <p className="text-fg-muted max-w-xs text-sm">
            Máte maximum {quota.limit} projektů. Další přidáte po smazání některého z nich.
          </p>
        ) : (
          <Link to="/projects/new" className={buttonClasses('primary')}>
            + Přidat projekt
          </Link>
        )}
      </Reveal>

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
          description="Vložte odkaz na veřejný repozitář na GitHubu. AI pak připraví jeho popis a konfiguraci, se kterou ho spustíte na svém počítači."
          action={
            <Link to="/projects/new" className={buttonClasses('primary')}>
              Přidat první projekt
              <ArrowRightIcon className="size-4" />
            </Link>
          }
        />
      )}

      {projects && projects.length > 0 && <ProjectList loaded={projects} />}
    </main>
  )
}
