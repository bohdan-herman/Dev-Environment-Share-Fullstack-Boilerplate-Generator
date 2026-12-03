import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState, type ReactNode } from 'react'

import { SparkIcon } from '../../components/icons'
import { EASE_OUT } from '../../components/motion/easing'
import { Spinner } from '../../components/ui/Spinner'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import { cn } from '../../lib/cn'

/**
 * Animované ukázky tří kroků z části „Jak to funguje“. Každá ukázka běží ve smyčce
 * fází (např. psaní odkazu → načítání → výsledek). Jsou čistě ilustrační: nic nevolají
 * a pro čtečky obrazovky jsou skryté (popis kroku je v textu vedle).
 */

export interface StepVisualProps {
  /** Animace běží (ukázka je vidět). */
  playing: boolean
}

/** Smyčka fází: každá fáze trvá zadanou dobu, po poslední začne znovu od první. */
function useLoop(durations: readonly number[], playing: boolean) {
  const still = usePrefersReducedMotion()
  const [state, setState] = useState({ phase: 0, cycle: 0 })

  useEffect(() => {
    if (still || !playing) return
    const timer = setTimeout(
      () =>
        setState(({ phase, cycle }) =>
          phase + 1 >= durations.length
            ? { phase: 0, cycle: cycle + 1 }
            : { phase: phase + 1, cycle },
        ),
      durations[state.phase],
    )
    return () => clearTimeout(timer)
  }, [state, durations, still, playing])

  // Při „Omezit pohyb“ se ukáže rovnou výsledná fáze.
  return still ? { phase: durations.length - 1, cycle: 0 } : state
}

/** Text, který se píše znak po znaku s kurzorem. */
function TypedText({ text, speed = 45 }: { text: string; speed?: number }) {
  const still = usePrefersReducedMotion()
  const [count, setCount] = useState(0)

  useEffect(() => {
    if (still || count >= text.length) return
    const timer = setTimeout(() => setCount((value) => value + 1), speed)
    return () => clearTimeout(timer)
  }, [count, text, speed, still])

  const shown = still ? text.length : count
  return (
    <>
      {text.slice(0, shown)}
      <span className="bg-primary animate-caret ml-px inline-block h-[1.1em] w-[2px] translate-y-[0.2em]" />
    </>
  )
}

/** Okno aplikace s tečkami v záhlaví. */
function Window({
  title,
  children,
  className,
}: {
  title: string
  children: ReactNode
  className?: string
}) {
  return (
    <div className={cn('border-border bg-bg/90 overflow-hidden rounded-xl border', className)}>
      <div className="border-border flex items-center gap-1.5 border-b px-3 py-2">
        <span className="size-2.5 rounded-full bg-[#ff5f57]" />
        <span className="size-2.5 rounded-full bg-[#febc2e]" />
        <span className="size-2.5 rounded-full bg-[#28c840]" />
        <span className="text-fg-subtle ml-2 font-mono text-[11px]">{title}</span>
      </div>
      <div className="p-4">{children}</div>
    </div>
  )
}

/** Vlastnosti pro prvek, který se objeví s malým zpožděním. */
function appear(delay = 0, y = 10) {
  return {
    initial: { opacity: 0, y },
    animate: { opacity: 1, y: 0 },
    transition: { delay, duration: 0.45, ease: EASE_OUT },
  }
}

function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        'border-border bg-surface text-fg-muted inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium',
        className,
      )}
    >
      {children}
    </span>
  )
}

/* ---------------------------------------------------------------- Krok 1 */

const LINK_PHASES = [2600, 1000, 4200] as const
const REPO_URL = 'https://github.com/demo/fastapi-todo'
const REPO_FILES = [
  { name: 'app/', size: '6 souborů' },
  { name: 'README.md', size: '2,1 kB' },
  { name: 'requirements.txt', size: '312 B' },
  { name: 'Dockerfile', size: '420 B' },
]

/** Krok 1: uživatel vloží odkaz, aplikace načte repozitář a ukáže jeho přehled. */
export function LinkVisual({ playing }: StepVisualProps) {
  const { phase, cycle } = useLoop(LINK_PHASES, playing)

  return (
    <div className="flex flex-col gap-3">
      <Window title="Přidat projekt">
        <div className="text-fg-subtle mb-1.5 text-xs font-medium">Odkaz na repozitář</div>
        <div
          className={cn(
            'border-border bg-surface flex h-10 items-center overflow-hidden rounded-lg border px-3 font-mono text-[13px] whitespace-nowrap transition-shadow',
            phase === 0 && 'border-primary ring-primary/20 ring-2',
          )}
        >
          {phase === 0 ? <TypedText key={cycle} text={REPO_URL} speed={55} /> : REPO_URL}
        </div>
        <motion.div
          key={`button-${cycle}-${phase}`}
          initial={phase === 1 ? { scale: 0.95 } : false}
          animate={{ scale: 1 }}
          transition={{ type: 'spring', bounce: 0.5, duration: 0.4 }}
          className={cn(
            'text-on-primary mt-3 flex h-9 items-center justify-center gap-2 rounded-lg text-sm font-medium',
            phase === 2 ? 'bg-success' : 'bg-primary',
          )}
        >
          {phase === 0 && 'Přidat projekt'}
          {phase === 1 && (
            <>
              <Spinner size="sm" decorative />
              Načítám repozitář z GitHubu…
            </>
          )}
          {phase === 2 && '✓ Projekt přidán'}
        </motion.div>
      </Window>

      <AnimatePresence>
        {phase === 2 && (
          <motion.div
            key={cycle}
            initial={{ opacity: 0, y: 16, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.45, ease: EASE_OUT }}
            className="border-border bg-surface-raised rounded-xl border p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">demo/fastapi-todo</span>
              <span className="text-link border-primary/30 rounded-full border px-2 py-0.5 text-[11px] font-medium">
                Rozpracovaný
              </span>
            </div>
            <motion.div {...appear(0.15)} className="mt-2 flex flex-wrap gap-1.5">
              <Chip>Python</Chip>
              <Chip>MIT</Chip>
              <Chip>★ 42</Chip>
              <Chip>větev main</Chip>
            </motion.div>
            <div className="border-border mt-3 divide-y overflow-hidden rounded-lg border font-mono text-[12px]">
              {REPO_FILES.map((file, index) => (
                <motion.div
                  key={file.name}
                  {...appear(0.3 + index * 0.12, 6)}
                  className="border-border flex items-center justify-between px-3 py-1.5"
                >
                  <span>
                    {file.name.endsWith('/') ? '📁' : '📄'} {file.name}
                  </span>
                  <span className="text-fg-subtle">{file.size}</span>
                </motion.div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/* ---------------------------------------------------------------- Krok 2 */

const AI_PHASES = [2200, 4800, 2800] as const
const SCANNED_FILES = ['README.md', 'requirements.txt', 'Dockerfile', 'app/main.py']

type Token = [text: string, className: string]
const KEY = 'text-link'
const PUNCT = 'text-fg-subtle'
const VALUE = 'text-fg'
const LITERAL = 'text-success'

const CONFIG_LINES: Token[][] = [
  [['# devshare.yml – vygenerováno AI', PUNCT]],
  [
    ['runtime', KEY],
    [': ', PUNCT],
    ['python 3.12', LITERAL],
  ],
  [
    ['install', KEY],
    [': ', PUNCT],
    ['pip install -r requirements.txt', VALUE],
  ],
  [
    ['services', KEY],
    [':', PUNCT],
  ],
  [
    ['  - ', PUNCT],
    ['postgres:16', LITERAL],
  ],
  [
    ['env', KEY],
    [':', PUNCT],
  ],
  [
    ['  DATABASE_URL', 'text-accent'],
    [': ', PUNCT],
    ['postgresql://db/app', VALUE],
  ],
  [
    ['run', KEY],
    [': ', PUNCT],
    ['uvicorn app.main:app --reload', VALUE],
  ],
  [
    ['port', KEY],
    [': ', PUNCT],
    ['8000', LITERAL],
  ],
]

const AI_STATUS = ['AI čte repozitář…', 'AI píše konfiguraci…', 'Konfigurace připravena']

/** Krok 2: umělá inteligence projde soubory repozitáře a napíše konfiguraci ke spuštění. */
export function AiVisual({ playing }: StepVisualProps) {
  const { phase, cycle } = useLoop(AI_PHASES, playing)

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span
          className={cn(
            'from-primary to-accent text-on-primary grid size-8 place-items-center rounded-lg bg-gradient-to-br',
            phase < 2 && 'animate-pulse',
          )}
        >
          <SparkIcon className="size-4" />
        </span>
        <AnimatePresence mode="wait">
          <motion.span
            key={phase}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.25 }}
            className={cn('text-sm font-medium', phase === 2 ? 'text-success' : 'text-fg')}
          >
            {AI_STATUS[phase]}
          </motion.span>
        </AnimatePresence>
      </div>

      <AnimatePresence mode="wait">
        {phase === 0 ? (
          <motion.div
            key={`scan-${cycle}`}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0, y: -8 }}
            className="border-border bg-bg/90 flex flex-col gap-1 rounded-xl border p-3 font-mono text-[12px]"
          >
            {SCANNED_FILES.map((file, index) => (
              <div
                key={file}
                className="relative flex items-center justify-between rounded px-2 py-1.5"
              >
                <motion.span
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: 1 }}
                  transition={{ delay: index * 0.4, duration: 0.4, ease: 'easeOut' }}
                  className="bg-primary/10 absolute inset-0 origin-left rounded"
                />
                <span className="relative">📄 {file}</span>
                <motion.span {...appear(index * 0.4 + 0.35, 0)} className="text-success relative">
                  ✓
                </motion.span>
              </div>
            ))}
          </motion.div>
        ) : (
          <motion.div
            key={`config-${cycle}`}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
          >
            <Window title="devshare.yml">
              <div className="flex flex-col gap-0.5 font-mono text-[12px] leading-relaxed">
                {CONFIG_LINES.map((line, index) => (
                  <motion.div
                    key={index}
                    initial={{ opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: phase === 1 ? index * 0.42 : 0, duration: 0.3 }}
                    // Na úzkém displeji se dlouhý řádek zalomí, místo aby přetekl z okna.
                    className="flex gap-3 whitespace-pre-wrap"
                  >
                    <span className="text-fg-subtle w-4 shrink-0 text-right select-none">
                      {index + 1}
                    </span>
                    <span className="min-w-0 break-words">
                      {line.map(([text, className], part) => (
                        <span key={part} className={className}>
                          {text}
                        </span>
                      ))}
                    </span>
                  </motion.div>
                ))}
              </div>
            </Window>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/* ---------------------------------------------------------------- Krok 3 */

const RUN_PHASES = [1400, 2600, 4400] as const
const PEOPLE = ['JN', 'MK', 'TS']

/** Krok 3: projekt se jedním příkazem spustí a ověřené prostředí se sdílí s ostatními. */
export function RunVisual({ playing }: StepVisualProps) {
  const { phase, cycle } = useLoop(RUN_PHASES, playing)

  return (
    <div className="flex flex-col gap-3">
      <Window title="terminál">
        <div className="flex min-h-[132px] flex-col gap-1.5 font-mono text-[12px]">
          <div>
            <span className="text-accent">$ </span>
            {phase === 0 ? (
              <TypedText key={cycle} text="devshare run" speed={80} />
            ) : (
              'devshare run'
            )}
          </div>
          {phase >= 1 && (
            <motion.div key={`install-${cycle}`} {...appear(0, 4)} className="flex flex-col gap-1">
              <span className="text-fg-muted">→ Instaluji závislosti…</span>
              <div className="bg-surface h-1.5 overflow-hidden rounded-full">
                <motion.div
                  initial={{ width: phase === 1 ? '0%' : '100%' }}
                  animate={{ width: '100%' }}
                  transition={{ duration: 2.2, ease: 'easeInOut' }}
                  className="from-primary to-accent h-full rounded-full bg-gradient-to-r"
                />
              </div>
            </motion.div>
          )}
          {phase === 2 && (
            <>
              <motion.span key={`a-${cycle}`} {...appear(0, 4)} className="text-success">
                ✓ Závislosti nainstalovány (24 balíčků)
              </motion.span>
              <motion.span key={`b-${cycle}`} {...appear(0.25, 4)} className="text-success">
                ✓ Databáze postgres:16 běží
              </motion.span>
              <motion.span key={`c-${cycle}`} {...appear(0.5, 4)} className="text-fg">
                ✓ Aplikace běží na <span className="text-link">http://localhost:8000</span>
              </motion.span>
            </>
          )}
        </div>
      </Window>

      <AnimatePresence>
        {phase === 2 && (
          <motion.div
            key={cycle}
            initial={{ opacity: 0, y: 16, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ delay: 0.8, duration: 0.45, ease: EASE_OUT }}
            className="border-border bg-surface-raised flex items-center justify-between gap-3 rounded-xl border p-4"
          >
            <div className="flex items-center gap-3">
              <div className="flex -space-x-2">
                {PEOPLE.map((initials) => (
                  <span
                    key={initials}
                    className="from-primary to-accent text-on-primary border-surface-raised grid size-8 place-items-center rounded-full border-2 bg-gradient-to-br text-[10px] font-bold"
                  >
                    {initials}
                  </span>
                ))}
              </div>
              <div className="flex flex-col">
                <span className="text-sm font-semibold">Sdíleno ve feedu</span>
                <span className="text-fg-subtle text-xs">★ 12 · 3 komentáře</span>
              </div>
            </div>
            <span className="text-success bg-success-bg inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium">
              <span className="bg-success animate-pulse-dot size-1.5 rounded-full" />
              Běží
            </span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
