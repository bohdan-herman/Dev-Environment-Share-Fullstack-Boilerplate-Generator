import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { createProject } from '../api/projects'
import { Backdrop } from '../components/Backdrop'
import { Reveal } from '../components/motion/Reveal'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { FormField } from '../components/ui/FormField'
import { fieldErrorsFromApi, formErrorMessage } from '../features/auth/validation'
import { validateRepoUrl } from '../features/projects/format'
import { RepoPicker } from '../features/github/RepoPicker'
import { useProjectQuota } from '../features/projects/useProjectQuota'
import { useToast } from '../features/toast/useToast'

export function NewProjectPage() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [repoUrl, setRepoUrl] = useState('')
  const [fieldError, setFieldError] = useState<string | undefined>()
  const [existingProjectId, setExistingProjectId] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const quota = useProjectQuota()
  const full = quota !== null && quota.remaining === 0

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const validation = validateRepoUrl(repoUrl)
    setFieldError(validation)
    if (validation) return
    await add(repoUrl.trim())
  }

  /** Přidá repozitář (z formuláře, nebo z výběru vlastních repozitářů). */
  async function add(url: string) {
    setFormError(null)
    setExistingProjectId(null)
    setRepoUrl(url)
    setSubmitting(true)
    try {
      const project = await createProject(url)
      showToast(`Projekt ${project.full_name} byl přidán.`)
      navigate(`/projects/${project.id}`)
    } catch (error) {
      const fieldErrors = fieldErrorsFromApi(error)
      if (fieldErrors.repo_url) {
        setFieldError(fieldErrors.repo_url)
        const details =
          error instanceof ApiError ? (error.details as { project_id?: string }) : null
        setExistingProjectId(details?.project_id ?? null)
      } else {
        setFormError(formErrorMessage(error))
      }
      setSubmitting(false)
    }
  }

  return (
    <main className="relative isolate -mt-16 overflow-hidden pt-16">
      <Backdrop className="opacity-70" />
      <div className="mx-auto flex w-full max-w-xl flex-col gap-6 px-4 py-8 sm:py-12">
        <Reveal as="div" className="text-sm">
          <nav>
            <Link to="/projects" className="text-link -my-1 inline-block py-1 hover:underline">
              ← Moje projekty
            </Link>
          </nav>
        </Reveal>
        <Reveal delay={0.05}>
          <h1 className="text-3xl font-bold">Přidat projekt</h1>
          <p className="text-fg-muted mt-2">
            Vložte odkaz na veřejný repozitář na GitHubu. Načteme jeho popis, licenci, strukturu a
            soubory potřebné ke spuštění.
          </p>
        </Reveal>

        <Reveal delay={0.12}>
          <Card className="p-4 shadow-[0_30px_80px_-40px_var(--app-glow)] sm:p-6">
            <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
              {full && (
                <Alert variant="error" title="Dosáhli jste limitu projektů">
                  Můžete mít nejvýše {quota.limit} projektů. Smažte některý v{' '}
                  <Link to="/projects" className="underline">
                    Mých projektech
                  </Link>
                  , chcete-li přidat další.
                </Alert>
              )}
              {formError && <Alert variant="error">{formError}</Alert>}
              <FormField
                label="Odkaz na repozitář"
                name="repo_url"
                type="url"
                inputMode="url"
                autoComplete="off"
                placeholder="https://github.com/vlastnik/repozitar"
                value={repoUrl}
                onChange={(event) => setRepoUrl(event.target.value)}
                error={fieldError}
                hint="Stačí odkaz z adresního řádku prohlížeče nebo z tlačítka Code."
                disabled={submitting || full}
              />
              {existingProjectId && (
                <Link
                  to={`/projects/${existingProjectId}`}
                  className="text-link text-sm font-medium hover:underline"
                >
                  Zobrazit existující projekt →
                </Link>
              )}
              <Button type="submit" loading={submitting} disabled={full} className="w-full">
                {submitting ? 'Načítám repozitář z GitHubu…' : 'Přidat projekt'}
              </Button>
            </form>
          </Card>
        </Reveal>

        <Reveal delay={0.16}>
          <RepoPicker onPick={(url) => void add(url)} disabled={submitting || full} />
        </Reveal>

        <Reveal as="ul" delay={0.2} className="text-fg-subtle flex flex-col gap-1 text-sm">
          <li>✓ Podporované jsou veřejné repozitáře na github.com.</li>
          <li>✓ Projekt je zatím rozpracovaný – vidíte ho jen vy.</li>
          <li>✓ AI analýzu pak spustíte na stránce projektu.</li>
        </Reveal>
      </div>
    </main>
  )
}
