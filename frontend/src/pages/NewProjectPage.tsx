import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { createProject } from '../api/projects'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { FormField } from '../components/ui/FormField'
import { fieldErrorsFromApi, formErrorMessage } from '../features/auth/validation'
import { validateRepoUrl } from '../features/projects/format'
import { useToast } from '../features/toast/useToast'

export function NewProjectPage() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [repoUrl, setRepoUrl] = useState('')
  const [fieldError, setFieldError] = useState<string | undefined>()
  const [existingProjectId, setExistingProjectId] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    setExistingProjectId(null)

    const validation = validateRepoUrl(repoUrl)
    setFieldError(validation)
    if (validation) return

    setSubmitting(true)
    try {
      const project = await createProject(repoUrl.trim())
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
    <main className="mx-auto flex w-full max-w-xl flex-col gap-6 px-4 py-10">
      <nav className="text-sm">
        <Link to="/projects" className="text-link hover:underline">
          ← Moje projekty
        </Link>
      </nav>
      <div>
        <h1 className="text-2xl font-bold">Přidat projekt</h1>
        <p className="text-fg-muted mt-2">
          Vložte odkaz na veřejný repozitář na GitHubu. Načteme jeho popis, licenci, strukturu a
          soubory potřebné ke spuštění.
        </p>
      </div>

      <Card className="p-6">
        <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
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
            disabled={submitting}
          />
          {existingProjectId && (
            <Link
              to={`/projects/${existingProjectId}`}
              className="text-link text-sm font-medium hover:underline"
            >
              Zobrazit existující projekt →
            </Link>
          )}
          <Button type="submit" loading={submitting} className="w-full">
            {submitting ? 'Načítám repozitář z GitHubu…' : 'Přidat projekt'}
          </Button>
        </form>
      </Card>

      <ul className="text-fg-subtle flex flex-col gap-1 text-sm">
        <li>✓ Podporované jsou veřejné repozitáře na github.com.</li>
        <li>✓ Projekt je zatím rozpracovaný – vidíte ho jen vy.</li>
      </ul>
    </main>
  )
}
