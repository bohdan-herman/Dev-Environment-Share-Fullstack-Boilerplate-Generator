import { useEffect, useId, useRef, useState } from 'react'
import { useBeforeUnload, useBlocker } from 'react-router'

import { ApiError } from '../../api/client'
import { updateConfig, type ConfigProblem, type ProjectConfig } from '../../api/config'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Textarea } from '../../components/ui/Textarea'
import { fieldErrorsFromApi, formErrorMessage } from '../auth/validation'
import { FileTabs, type FileMark } from './FileTabs'

/** Stejný limit jako na serveru (MAX_DESCRIPTION). */
const MAX_DESCRIPTION = 5000

interface ConfigEditorProps {
  projectId: string
  config: ProjectConfig
  onSaved: (config: ProjectConfig) => void
  /** Zavřít editor bez uložení. */
  onClose: () => void
  /** Konfigurace se mezitím změnila – zavřít editor a načíst novou. */
  onOutdated: () => void
}

interface SaveError {
  message: string
  /** Problémy z bezpečnostní kontroly podle souborů. */
  problems: ConfigProblem[]
  /** Konfigurace se mezitím změnila jinde – uložit už nejde, jen načíst novou. */
  conflict: boolean
}

/** Úprava popisu a souborů. Server uloží jen konfiguraci, která projde bezpečnostní kontrolou. */
export function ConfigEditor({
  projectId,
  config,
  onSaved,
  onClose,
  onOutdated,
}: ConfigEditorProps) {
  const id = useId()
  const [description, setDescription] = useState(config.description)
  const [files, setFiles] = useState(config.files)
  const [activePath, setActivePath] = useState(config.files[0]?.path ?? '')
  const [saving, setSaving] = useState(false)
  const [descriptionError, setDescriptionError] = useState<string | null>(null)
  const [error, setError] = useState<SaveError | null>(null)
  const [confirmClose, setConfirmClose] = useState(false)
  const descriptionRef = useRef<HTMLTextAreaElement>(null)
  const fileRef = useRef<HTMLTextAreaElement>(null)

  const problems = error?.problems ?? []
  const active = files.find((file) => file.path === activePath)
  const activeProblems = problems.filter((problem) => problem.path === activePath)
  // Problém celé konfigurace nemá záložku, u které by se ukázal.
  const generalProblems = problems.filter(({ path }) => !files.some((file) => file.path === path))

  const changed = files.filter((file, index) => file.content !== config.files[index].content)
  const dirty = description !== config.description || changed.length > 0
  const marks: Partial<Record<string, FileMark>> = {}
  for (const file of changed) marks[file.path] = 'changed'
  for (const problem of problems) marks[problem.path] = 'error'

  // Neuložená práce se nesmí ztratit zavřením karty ani kliknutím na odkaz v aplikaci.
  // Přesměrování aplikace (odhlášení, smazání projektu) nahrazují historii a projdou.
  useBeforeUnload((event) => {
    if (dirty) event.preventDefault()
  })
  const blocker = useBlocker(
    ({ currentLocation, nextLocation, historyAction }) =>
      dirty && historyAction !== 'REPLACE' && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (error?.problems.length) fileRef.current?.focus()
  }, [error])

  function editFile(content: string) {
    setFiles((current) =>
      current.map((file) => (file.path === activePath ? { ...file, content } : file)),
    )
  }

  function rejectDescription(message: string) {
    setDescriptionError(message)
    descriptionRef.current?.focus()
  }

  async function save() {
    setError(null)
    setDescriptionError(null)
    if (!description.trim()) {
      rejectDescription('Popis nesmí být prázdný.')
      return
    }
    setSaving(true)
    try {
      onSaved(await updateConfig(projectId, { description, files, updated_at: config.updated_at }))
    } catch (caught) {
      setSaving(false)
      const code = caught instanceof ApiError ? caught.code : null
      const invalidDescription =
        code === 'validation_error' && fieldErrorsFromApi(caught).description
      if (invalidDescription) {
        rejectDescription(invalidDescription)
        return
      }
      const found =
        code === 'unsafe_config' ? ((caught as ApiError).details as ConfigProblem[]) : []
      const firstBroken = files.find((file) => found.some(({ path }) => path === file.path))
      // Zůstat u otevřeného souboru, pokud je chyba (i) v něm.
      if (firstBroken && !found.some(({ path }) => path === activePath)) {
        setActivePath(firstBroken.path)
      }
      setError({
        message: formErrorMessage(caught),
        problems: found,
        conflict: code === 'config_changed',
      })
    }
  }

  const close = () => (dirty ? setConfirmClose(true) : onClose())

  return (
    <form
      aria-label="Úprava konfigurace"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
      className="flex flex-col gap-4"
    >
      {error && (
        <Alert variant="error">
          <p>
            {error.message}
            {problems.length > 0 && ' Opravte označené soubory a uložte je znovu.'}
          </p>
          <ProblemList problems={generalProblems} />
          {error.conflict && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" onClick={onOutdated}>
                Zahodit úpravy a načíst novou verzi
              </Button>
              <span>Text, který chcete zachovat, si nejdřív zkopírujte.</span>
            </div>
          )}
        </Alert>
      )}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-1 lg:col-span-5">
          <label htmlFor={`${id}-popis`} className="text-sm font-medium">
            Popis projektu
          </label>
          <Textarea
            ref={descriptionRef}
            id={`${id}-popis`}
            value={description}
            maxLength={MAX_DESCRIPTION}
            readOnly={saving}
            invalid={descriptionError !== null}
            aria-describedby={descriptionError ? `${id}-popis-chyba` : undefined}
            onChange={(event) => setDescription(event.target.value)}
            className="min-h-40 flex-1 text-sm leading-relaxed"
            autoFocus
          />
          {descriptionError && (
            <p id={`${id}-popis-chyba`} className="text-danger text-sm">
              {descriptionError}
            </p>
          )}
        </div>
        {active && (
          <div className="min-w-0 lg:col-span-7">
            <FileTabs
              paths={files.map((file) => file.path)}
              active={activePath}
              onChange={setActivePath}
              marks={marks}
            >
              <Textarea
                key={activePath}
                ref={fileRef}
                value={active.content}
                readOnly={saving}
                invalid={activeProblems.length > 0}
                aria-label={`Obsah souboru ${activePath}`}
                aria-describedby={activeProblems.length > 0 ? `${id}-soubor-chyby` : undefined}
                onChange={(event) => editFile(event.target.value)}
                spellCheck={false}
                autoCapitalize="off"
                autoCorrect="off"
                wrap="off"
                className="h-96 resize-y rounded-none border-0 p-4 font-mono text-xs leading-relaxed focus:ring-inset sm:text-sm"
              />
              {activeProblems.length > 0 && (
                <div
                  id={`${id}-soubor-chyby`}
                  className="border-danger/30 bg-danger-bg text-danger border-t px-4 py-2 text-sm"
                >
                  <ProblemList problems={activeProblems} />
                </div>
              )}
            </FileTabs>
          </div>
        )}
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" size="sm" onClick={close} disabled={saving}>
          Zrušit
        </Button>
        <Button type="submit" size="sm" loading={saving} disabled={!dirty}>
          {saving ? 'Ukládám…' : 'Uložit'}
        </Button>
      </div>

      <ConfirmDialog
        open={confirmClose || blocker.state === 'blocked'}
        title="Zahodit neuložené úpravy?"
        confirmLabel="Zahodit"
        cancelLabel="Pokračovat v úpravách"
        danger
        onConfirm={() => (blocker.state === 'blocked' ? blocker.proceed() : onClose())}
        onCancel={() => {
          setConfirmClose(false)
          if (blocker.state === 'blocked') blocker.reset()
        }}
      >
        Změny v popisu a souborech se neuloží.
      </ConfirmDialog>
    </form>
  )
}

function ProblemList({ problems }: { problems: ConfigProblem[] }) {
  if (problems.length === 0) return null
  return (
    <ul className="list-disc pl-5">
      {problems.map(({ path, message }) => (
        <li key={`${path}:${message}`} className="break-words">
          {message}
        </li>
      ))}
    </ul>
  )
}
