import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react'

import { cn } from '../../lib/cn'

export type FileMark = 'changed' | 'error'

interface FileTabsProps {
  paths: string[]
  active: string
  onChange: (path: string) => void
  /** Značka u názvu souboru: neuložená změna nebo chyba. */
  marks?: Partial<Record<string, FileMark>>
  /** Obsah vybraného souboru. */
  children: ReactNode
}

const MARKS: Record<FileMark, { className: string; label: string }> = {
  changed: { className: 'bg-primary', label: 'upraveno' },
  error: { className: 'bg-danger', label: 'chyba' },
}

/** Soubory v záložkách. Mezi záložkami se přechází šipkami, klávesami Home a End. */
export function FileTabs({ paths, active, onChange, marks = {}, children }: FileTabsProps) {
  const id = useId()
  const tabs = useRef<Array<HTMLButtonElement | null>>([])
  const activeIndex = paths.indexOf(active)

  function onKeyDown(event: KeyboardEvent) {
    const last = paths.length - 1
    const next = {
      ArrowRight: activeIndex === last ? 0 : activeIndex + 1,
      ArrowLeft: activeIndex === 0 ? last : activeIndex - 1,
      Home: 0,
      End: last,
    }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onChange(paths[next])
    tabs.current[next]?.focus()
  }

  return (
    <div className="border-border flex min-w-0 flex-col overflow-hidden rounded-lg border">
      <div
        role="tablist"
        aria-label="Soubory konfigurace"
        onKeyDown={onKeyDown}
        className="border-border bg-surface flex overflow-x-auto border-b"
      >
        {paths.map((path, index) => {
          const selected = path === active
          const mark = marks[path]
          return (
            <button
              key={path}
              ref={(element) => {
                tabs.current[index] = element
              }}
              type="button"
              role="tab"
              id={`${id}-tab-${index}`}
              aria-label={mark ? `${path} (${MARKS[mark].label})` : undefined}
              aria-selected={selected}
              aria-controls={`${id}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onChange(path)}
              className={cn(
                'flex shrink-0 items-center gap-2 border-b-2 px-3 py-2 font-mono text-sm -outline-offset-2 transition-colors',
                selected
                  ? 'border-primary text-fg bg-surface-raised'
                  : 'text-fg-muted hover:text-fg border-transparent',
              )}
            >
              {path}
              {mark && (
                <span
                  aria-hidden="true"
                  className={cn('size-1.5 rounded-full', MARKS[mark].className)}
                />
              )}
            </button>
          )
        })}
      </div>
      <div
        role="tabpanel"
        id={`${id}-panel`}
        aria-labelledby={`${id}-tab-${activeIndex}`}
        className="flex min-w-0 flex-1 flex-col"
      >
        {children}
      </div>
    </div>
  )
}
