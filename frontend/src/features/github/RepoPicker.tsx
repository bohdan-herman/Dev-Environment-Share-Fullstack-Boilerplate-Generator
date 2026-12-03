import { useCallback, useMemo, useState } from 'react'
import { Link } from 'react-router'

import { getGitHubStatus, listMyGitHubRepositories } from '../../api/github'
import { GitHubLogo } from '../../components/brandLogos'
import { StarIcon } from '../../components/icons'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Skeleton'
import { useApiData } from '../../hooks/useApiData'
import { formatNumber } from '../projects/format'

interface RepoPickerProps {
  /** Přidá repozitář jako projekt (stejně jako odeslání formuláře). */
  onPick: (url: string) => void
  disabled: boolean
}

/** Výběr z vlastních veřejných repozitářů na GitHubu (jen s připojeným GitHubem). */
export function RepoPicker({ onPick, disabled }: RepoPickerProps) {
  const loadStatus = useCallback((signal: AbortSignal) => getGitHubStatus(signal), [])
  const status = useApiData(loadStatus).data

  if (status === null) return null
  if (!status.connected) {
    return (
      <Card className="flex items-center gap-3 p-4 text-sm">
        <GitHubLogo className="size-5 shrink-0" />
        <p className="text-fg-muted">
          <Link to="/account" className="text-link font-medium hover:underline">
            Připojte GitHub
          </Link>{' '}
          a vyberte projekt z vlastních repozitářů.
        </p>
      </Card>
    )
  }
  return <RepositoryList onPick={onPick} disabled={disabled} login={status.login} />
}

function RepositoryList({ onPick, disabled, login }: RepoPickerProps & { login: string | null }) {
  const load = useCallback((signal: AbortSignal) => listMyGitHubRepositories(signal), [])
  const { data: repositories, loading, error } = useApiData(load)
  const [query, setQuery] = useState('')

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return (repositories ?? []).filter(
      (repo) =>
        !needle ||
        repo.full_name.toLowerCase().includes(needle) ||
        (repo.description ?? '').toLowerCase().includes(needle),
    )
  }, [repositories, query])

  return (
    <Card as="section" aria-label="Vaše repozitáře na GitHubu" className="flex flex-col gap-3 p-0!">
      <div className="border-border flex flex-col gap-2 border-b p-4">
        <h2 className="flex items-center gap-2 font-semibold">
          <GitHubLogo className="size-4" />
          Vaše repozitáře{login && <span className="text-fg-subtle font-normal">@{login}</span>}
        </h2>
        <input
          type="search"
          aria-label="Hledat ve vašich repozitářích"
          placeholder="Hledat podle názvu nebo popisu…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="border-border bg-surface rounded-lg border px-3 py-2 text-sm"
        />
      </div>

      {loading && (
        <div className="flex flex-col gap-2 px-4 pb-4">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      )}
      {error !== null && (
        <p className="text-danger px-4 pb-4 text-sm">Repozitáře se nepodařilo načíst.</p>
      )}
      {repositories && filtered.length === 0 && (
        <p className="text-fg-subtle px-4 pb-4 text-sm">Žádný veřejný repozitář neodpovídá.</p>
      )}
      {filtered.length > 0 && (
        <ul className="divide-border max-h-80 divide-y overflow-auto">
          {filtered.map((repo) => (
            <li key={repo.full_name} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate font-medium">{repo.full_name}</p>
                <p className="text-fg-subtle flex flex-wrap items-center gap-x-2 text-xs">
                  {repo.language && <span>{repo.language}</span>}
                  <span className="inline-flex items-center gap-0.5">
                    <StarIcon className="size-3" />
                    {formatNumber(repo.stars)}
                  </span>
                  {repo.description && <span className="truncate">{repo.description}</span>}
                </p>
              </div>
              {repo.already_added ? (
                <span className="text-fg-subtle shrink-0 text-xs">Přidáno</span>
              ) : (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={disabled}
                  onClick={() => onPick(repo.html_url)}
                  aria-label={`Přidat ${repo.full_name}`}
                >
                  Přidat
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
