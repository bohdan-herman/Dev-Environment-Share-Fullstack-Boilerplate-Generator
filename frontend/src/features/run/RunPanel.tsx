import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from 'react'

import type { ProjectConfig } from '../../api/config'
import type { ProjectDetail } from '../../api/projects'
import { downloadRunPackage } from '../../api/run'
import { PlayIcon } from '../../components/icons'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { cn } from '../../lib/cn'
import { saveFile } from '../../lib/download'
import { formErrorMessage } from '../auth/validation'
import { shortSha } from '../projects/format'
import { useCopy } from '../toast/useCopy'
import { useToast } from '../toast/useToast'
import {
  COMMANDS,
  detectSystem,
  isRunConfirmed,
  rememberRunConfirmed,
  SYSTEM_LABELS,
  type RunSystem,
} from './runGuide'

interface RunPanelProps {
  project: ProjectDetail
  config: ProjectConfig
}

const LINK = 'text-link hover:underline'

/** Stažení balíčku a návod, jak projekt spustit v Dockeru na vlastním počítači. */
export function RunPanel({ project, config }: RunPanelProps) {
  const { showToast } = useToast()
  const [system, setSystem] = useState<RunSystem>(() => detectSystem())
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const downloadButton = useRef<HTMLButtonElement>(null)
  const closeDialog = useCallback(() => setConfirmOpen(false), [])
  // Stejně se jmenuje i složka uvnitř archivu.
  const folder = `devshare-${project.repo_owner}-${project.repo_name}`
  const commands = COMMANDS[system]

  // Tlačítko je během stahování zablokované a prohlížeč mu vezme fokus. Vrátit ho, pokud
  // uživatel mezitím nepřešel jinam.
  useEffect(() => {
    if (!downloading) return
    const button = downloadButton.current
    return () => {
      if (document.activeElement === document.body) button?.focus()
    }
  }, [downloading])

  async function download() {
    setConfirmOpen(false)
    setDownloading(true)
    setError(null)
    try {
      saveFile(await downloadRunPackage(project.id), `${folder}.zip`)
      showToast('Balíček se stahuje. Rozbalte ho a pokračujte dalším krokem.')
    } catch (caught) {
      setError(formErrorMessage(caught))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <Card as="section" aria-labelledby="spustit-lokalne" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3 sm:gap-4">
          <span
            aria-hidden="true"
            className="bg-primary/10 text-link grid size-10 shrink-0 place-items-center rounded-lg"
          >
            <PlayIcon className="size-5" />
          </span>
          <div className="min-w-0">
            <h2 id="spustit-lokalne" className="font-semibold">
              Spustit lokálně
            </h2>
            <p className="text-fg-muted text-sm">
              Projekt poběží v Dockeru na vašem počítači, z commitu{' '}
              <code>{shortSha(config.commit_sha ?? '')}</code>.
            </p>
          </div>
        </div>
        <SystemPicker value={system} onChange={setSystem} />
      </div>

      <ol className="grid grid-cols-1 gap-x-6 gap-y-4 text-sm md:grid-cols-2">
        <Step number={1} title="Připravte si Docker a Git">
          <p>
            Nainstalujte{' '}
            <a
              href="https://docs.docker.com/get-started/get-docker/"
              target="_blank"
              rel="noopener noreferrer"
              className={LINK}
            >
              Docker
            </a>{' '}
            a{' '}
            <a
              href="https://git-scm.com/downloads"
              target="_blank"
              rel="noopener noreferrer"
              className={LINK}
            >
              Git
            </a>
            . Docker spusťte.
          </p>
        </Step>
        <Step number={2} title="Stáhněte a rozbalte balíček">
          <p>Obsahuje konfiguraci, skripty a návod. Kód projektu stáhne až skript z GitHubu.</p>
          <Button
            ref={downloadButton}
            size="sm"
            className="self-start"
            loading={downloading}
            onClick={() => (isRunConfirmed(project.id) ? void download() : setConfirmOpen(true))}
          >
            Stáhnout balíček
          </Button>
          {error && <Alert variant="error">{error}</Alert>}
        </Step>
        <Step number={3} title="Spusťte skript">
          <p>
            Ve složce <code className="break-all">{folder}</code> otevřete terminál a zadejte:
          </p>
          <Command text={commands.start} label="příkaz ke spuštění" />
        </Step>
        <Step number={4} title="Otevřete aplikaci">
          {config.addresses.length > 0 ? (
            <ul className="flex flex-col gap-1">
              {config.addresses.map((address) => (
                <li key={`${address.service} ${address.url}`} className="break-words">
                  {config.addresses.length > 1 && `${address.service}: `}
                  <a
                    href={address.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={cn(LINK, 'font-mono')}
                  >
                    {address.url}
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <p>Projekt nemá webovou adresu. Co dělá, uvidíte ve výpisu v terminálu.</p>
          )}
          <p>Projekt ukončíte příkazem:</p>
          <Command text={commands.stop} label="příkaz k ukončení" />
        </Step>
      </ol>

      <ConfirmDialog
        open={confirmOpen}
        title="Spouštíte cizí kód"
        confirmLabel="Rozumím, stáhnout"
        onConfirm={() => {
          rememberRunConfirmed(project.id)
          void download()
        }}
        onCancel={closeDialog}
      >
        Kód projektu <strong className="text-fg break-words">{project.full_name}</strong> nikdo
        nekontroluje. V Dockeru běží odděleně od vašich souborů, má ale přístup k internetu. Spusťte
        ho, jen když jeho autorovi věříte.
      </ConfirmDialog>
    </Card>
  )
}

function SystemPicker({
  value,
  onChange,
}: {
  value: RunSystem
  onChange: (system: RunSystem) => void
}) {
  return (
    <fieldset className="border-border bg-surface flex rounded-lg border p-1 text-sm">
      <legend className="sr-only">Operační systém</legend>
      {(Object.keys(SYSTEM_LABELS) as RunSystem[]).map((system) => (
        <label
          key={system}
          className={cn(
            'has-focus-visible:outline-focus cursor-pointer rounded-md px-3 py-1 has-focus-visible:outline-2 has-focus-visible:outline-offset-2',
            system === value
              ? 'bg-surface-raised text-fg shadow-sm'
              : 'text-fg-muted hover:text-fg',
          )}
        >
          <input
            type="radio"
            name="system"
            className="sr-only"
            checked={system === value}
            onChange={() => onChange(system)}
          />
          {SYSTEM_LABELS[system]}
        </label>
      ))}
    </fieldset>
  )
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <li className="flex min-w-0 gap-3">
      <span
        aria-hidden="true"
        className="border-border text-fg-muted grid size-6 shrink-0 place-items-center rounded-full border text-xs font-semibold"
      >
        {number}
      </span>
      <div className="text-fg-muted flex min-w-0 flex-1 flex-col gap-2">
        <h3 className="text-fg font-semibold">{title}</h3>
        {children}
      </div>
    </li>
  )
}

function Command({ text, label }: { text: string; label: string }) {
  const copy = useCopy()
  return (
    <div className="border-border bg-surface flex items-center gap-2 rounded-lg border py-1 pr-1 pl-3">
      <code className="text-fg min-w-0 flex-1 text-xs sm:text-sm">
        {/* Na úzké obrazovce se příkaz láme jen v mezerách, ne za pomlčkou přepínače. */}
        {text.split(' ').map((word, index) => (
          <Fragment key={index}>
            {index > 0 && ' '}
            <span className="whitespace-nowrap">{word}</span>
          </Fragment>
        ))}
      </code>
      <Button
        variant="secondary"
        size="sm"
        aria-label={`Kopírovat ${label}`}
        onClick={() => void copy(text, 'Příkaz je zkopírovaný.')}
      >
        Kopírovat
      </Button>
    </div>
  )
}
