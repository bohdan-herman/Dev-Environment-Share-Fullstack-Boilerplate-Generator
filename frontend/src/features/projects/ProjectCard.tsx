import { Link } from 'react-router'

import type { ProjectStatus, ProjectSummary } from '../../api/projects'
import { StaggerItem } from '../../components/motion/Reveal'
import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Skeleton'
import { formatNumber, licenseLabel } from './format'

const STATUS_LABELS: Record<ProjectStatus, string> = {
  draft: 'Rozpracovaný',
  published: 'Zveřejněný',
}

export function StatusBadge({ status }: { status: ProjectStatus }) {
  return (
    <Badge variant={status === 'published' ? 'success' : 'primary'}>{STATUS_LABELS[status]}</Badge>
  )
}

/** Štítky s jazykem, licencí a počtem hvězd. */
export function ProjectMeta({ project }: { project: ProjectSummary }) {
  return (
    <div className="text-fg-subtle flex flex-wrap items-center gap-2 text-xs">
      {project.primary_language && <Badge>{project.primary_language}</Badge>}
      <Badge>{licenseLabel(project.license_spdx)}</Badge>
      <span aria-label={`${formatNumber(project.stars)} hvězd`}>
        ★ {formatNumber(project.stars)}
      </span>
    </div>
  )
}

/** Karta projektu v seznamu – celá je odkazem na detail. Objeví se animací v pořadí seznamu. */
export function ProjectCard({ project }: { project: ProjectSummary }) {
  return (
    <StaggerItem as="li">
      <Card
        interactive
        // Odkaz nemá vlastní obrys – při ovládání klávesnicí se zvýrazní celá karta.
        className="has-[a:focus-visible]:ring-focus relative flex h-full flex-col gap-2 p-5 has-[a:focus-visible]:ring-2"
      >
        <div className="flex items-start justify-between gap-2">
          <h2 className="font-semibold break-all">
            {/* Roztažený odkaz – kliknout jde kamkoli na kartu. */}
            <Link
              to={`/projects/${project.id}`}
              className="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none"
            >
              {project.full_name}
            </Link>
          </h2>
          <StatusBadge status={project.status} />
        </div>
        <p className="text-fg-muted line-clamp-2 text-sm">
          {project.description ?? 'Repozitář nemá popis.'}
        </p>
        <div className="mt-auto pt-1">
          <ProjectMeta project={project} />
        </div>
      </Card>
    </StaggerItem>
  )
}

/** Zástupné karty během načítání seznamu. */
export function ProjectCardSkeletons({ count = 3 }: { count?: number }) {
  return (
    <div role="status" className="grid gap-3 sm:grid-cols-2">
      <span className="sr-only">Načítání projektů…</span>
      {Array.from({ length: count }, (_, index) => (
        <Card key={index} className="flex flex-col gap-3">
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-1/2" />
        </Card>
      ))}
    </div>
  )
}
