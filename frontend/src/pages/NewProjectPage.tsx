import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { createProject } from '../api/projects'
import { FormField } from '../components/ui/FormField'
import { fieldErrorsFromApi, formErrorMessage } from '../features/auth/validation'
import { validateRepoUrl } from '../features/projects/format'

export function NewProjectPage() {
  const navigate = useNavigate()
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
    <main className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-12">
      <nav className="text-sm">
        <Link to="/projects" className="text-link hover:underline">
          ← Moje projekty
        </Link>
      </nav>
      <header>
        <h1 className="text-2xl font-bold">Přidat projekt</h1>
        <p className="text-fg-muted mt-2">
          Vložte odkaz na veřejný repozitář na GitHubu. Načteme jeho popis, licenci, strukturu a
          soubory potřebné ke spuštění.
        </p>
      </header>

      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        {formError && (
          <p role="alert" className="bg-danger-bg text-danger rounded-lg px-3 py-2 text-sm">
            {formError}
          </p>
        )}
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
        <button
          type="submit"
          disabled={submitting}
          className="bg-primary text-on-primary hover:bg-primary-hover rounded-lg px-4 py-2 font-medium disabled:opacity-60"
        >
          {submitting ? 'Načítám repozitář z GitHubu…' : 'Přidat projekt'}
        </button>
      </form>
    </main>
  )
}
