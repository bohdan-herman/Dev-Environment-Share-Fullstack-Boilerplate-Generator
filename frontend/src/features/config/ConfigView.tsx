import { useState } from 'react'

import type { AnalysisResult } from '../../api/ai'
import type { ConfigFile, ProjectConfig } from '../../api/config'
import { Alert } from '../../components/ui/Alert'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { copyText } from '../../lib/clipboard'
import { useToast } from '../toast/useToast'
import { FileTabs } from './FileTabs'

const CONFIDENCE_LABELS: Record<AnalysisResult['confidence'], string> = {
  high: 'vysoká',
  medium: 'střední',
  low: 'nízká',
}

interface ConfigViewProps {
  config: ProjectConfig
  technologies: string[]
  /** Poznámky z analýzy – vidí je jen autor (null = nejsou k dispozici). */
  result: AnalysisResult | null
}

/** Popis, technologie, upozornění a soubory konfigurace jen pro čtení. */
export function ConfigView({ config, technologies, result }: ConfigViewProps) {
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <div className="flex min-w-0 flex-col gap-4 lg:col-span-5">
        <p className="text-fg-muted text-sm leading-relaxed break-words whitespace-pre-line">
          {config.description}
        </p>
        {technologies.length > 0 && (
          <ul aria-label="Technologie" className="flex flex-wrap gap-1.5">
            {technologies.map((name) => (
              <li key={name} className="max-w-full">
                <Badge className="max-w-full break-words">{name}</Badge>
              </li>
            ))}
          </ul>
        )}
        {result && <AnalysisNotes result={result} />}
      </div>
      <div className="min-w-0 lg:col-span-7">
        {config.files.length > 0 ? (
          <Files files={config.files} />
        ) : (
          <Alert title="Bez souborů ke spuštění">
            Pro tento projekt se konfiguraci nepodařilo připravit, k dispozici je jen popis.
          </Alert>
        )}
      </div>
    </div>
  )
}

/** Na co si dát pozor a co AI při analýze neviděla. */
function AnalysisNotes({ result }: { result: AnalysisResult }) {
  return (
    <div className="flex flex-col gap-2 text-sm">
      {result.warnings.length > 0 && (
        <section
          aria-label="Upozornění"
          className="border-border bg-surface rounded-lg border px-3 py-2"
        >
          <h3 className="font-semibold">Upozornění</h3>
          <NoteList items={result.warnings} />
        </section>
      )}
      {result.input_notes.length > 0 && (
        <details className="text-fg-muted">
          <summary className="cursor-pointer">Co AI neviděla celé</summary>
          <NoteList items={result.input_notes} />
        </details>
      )}
      <p className="text-fg-subtle text-xs">
        Jistota AI, že se projekt spustí: {CONFIDENCE_LABELS[result.confidence]}
      </p>
    </div>
  )
}

function NoteList({ items }: { items: string[] }) {
  return (
    <ul className="text-fg-muted mt-1 list-disc pl-5">
      {items.map((item) => (
        <li key={item} className="break-words">
          {item}
        </li>
      ))}
    </ul>
  )
}

function Files({ files }: { files: ConfigFile[] }) {
  const { showToast } = useToast()
  const [selected, setSelected] = useState(files[0].path)
  // Po nové analýze už vybraný soubor nemusí existovat.
  const file = files.find((item) => item.path === selected) ?? files[0]

  async function copy() {
    if (await copyText(file.content)) showToast(`Soubor ${file.path} je zkopírovaný.`)
    else showToast('Kopírování se nepovedlo. Označte text a zkopírujte ho ručně.', 'error')
  }

  return (
    <FileTabs paths={files.map((item) => item.path)} active={file.path} onChange={setSelected}>
      <div className="relative">
        <Button
          variant="secondary"
          size="sm"
          className="absolute! top-2 right-2"
          aria-label={`Kopírovat ${file.path}`}
          onClick={() => void copy()}
        >
          Kopírovat
        </Button>
        {/* Fokus na kódu umožní posouvat ho i klávesnicí. */}
        <pre
          key={file.path}
          tabIndex={0}
          aria-label={`Obsah souboru ${file.path}`}
          className="max-h-112 min-h-40 overflow-auto p-4 pt-12 text-xs leading-relaxed -outline-offset-2 sm:text-sm"
        >
          <code>{file.content}</code>
        </pre>
      </div>
    </FileTabs>
  )
}
