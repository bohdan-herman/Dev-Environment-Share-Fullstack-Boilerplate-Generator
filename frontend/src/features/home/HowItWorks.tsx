import { AnimatePresence, motion, useInView } from 'motion/react'
import { useCallback, useEffect, useRef, useState, type ComponentType, type SVGProps } from 'react'

import { LinkIcon, RocketIcon, SparkIcon } from '../../components/icons'
import { EASE_OUT } from '../../components/motion/easing'
import { Reveal } from '../../components/motion/Reveal'
import { Badge } from '../../components/ui/Badge'
import { useMediaQuery } from '../../hooks/useMediaQuery'
import { cn } from '../../lib/cn'
import { AiVisual, LinkVisual, RunVisual, type StepVisualProps } from './StepVisuals'

interface Step {
  title: string
  text: string
  /** Co krok konkrétně dělá (krátké body pod popisem). */
  points: string[]
  icon: ComponentType<SVGProps<SVGSVGElement>>
  visual: ComponentType<StepVisualProps>
  /** Co ke kroku přibude v dalších výstupech projektu. */
  upcoming?: string
}

const STEPS: Step[] = [
  {
    title: 'Vložte odkaz',
    text: 'Stačí odkaz na veřejný repozitář na GitHubu. Načteme popis, licenci, strukturu a soubory potřebné ke spuštění.',
    points: ['Ověříme, že repozitář existuje a je veřejný', 'Uložíme strukturu a klíčové soubory'],
    icon: LinkIcon,
    visual: LinkVisual,
  },
  {
    title: 'AI připraví konfiguraci',
    text: 'Umělá inteligence projde repozitář, popíše, k čemu projekt je, a připraví konfiguraci pro Docker.',
    points: [
      'Pozná jazyk, závislosti i potřebné databáze',
      'Konfiguraci můžete upravit, každou verzi zkontrolujeme kvůli bezpečnosti',
    ],
    icon: SparkIcon,
    visual: AiVisual,
  },
  {
    title: 'Spusťte u sebe',
    text: 'Stáhnete malý balíček a projekt spustíte v Dockeru na svém počítači jedním příkazem.',
    points: ['Skript stáhne kód, sestaví ho a ukáže adresu aplikace', 'Pro macOS, Linux i Windows'],
    icon: RocketIcon,
    visual: RunVisual,
    upcoming: 'Sdílení s ostatními a spuštění přímo v prohlížeči',
  },
]

/** Široká obrazovka: kroky vlevo, ukázka vpravo zůstává na místě. */
const DESKTOP_QUERY = '(min-width: 1024px)'

interface StepBlockProps {
  step: Step
  index: number
  active: boolean
  desktop: boolean
  onActive: (index: number) => void
}

/**
 * Jeden krok. Objeví se, když k němu uživatel doroluje, a zase zmizí, když odroluje pryč.
 * Na široké obrazovce je zvýrazněný jen krok uprostřed obrazovky (k němu patří ukázka vpravo),
 * na mobilu má ukázku přímo pod sebou.
 */
function StepBlock({ step, index, active, desktop, onActive }: StepBlockProps) {
  const ref = useRef<HTMLLIElement>(null)
  // Prvek protíná vodorovnou čáru ve středu obrazovky.
  const atCenter = useInView(ref, { margin: '-50% 0px -50% 0px' })

  useEffect(() => {
    if (atCenter) onActive(index)
  }, [atCenter, index, onActive])

  return (
    <motion.li
      ref={ref}
      // Spojovací čára na úvodní stránce vede ke krokům střídavě zleva a zprava.
      data-flow-stop={index % 2 === 0 ? 'left' : 'right'}
      initial={{ opacity: 0, y: 70, filter: 'blur(8px)' }}
      whileInView={{ opacity: desktop && !active ? 0.25 : 1, y: 0, filter: 'blur(0px)' }}
      viewport={{ amount: 0.3 }}
      transition={{ duration: 0.7, ease: EASE_OUT }}
      // Na tabletu stojí text a ukázka vedle sebe, na mobilu ukázka pod textem.
      className="flex min-w-0 flex-col gap-6 md:grid md:grid-cols-2 md:items-center md:gap-8 lg:flex lg:min-h-[78vh] lg:items-stretch lg:justify-center"
    >
      <div className="flex min-w-0 flex-col gap-4">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="from-primary to-accent text-on-primary grid size-12 place-items-center rounded-xl bg-gradient-to-br shadow-[0_10px_30px_-10px_var(--app-glow)]"
          >
            <step.icon className="size-6" />
          </span>
          <span className="text-fg-subtle font-mono text-sm">0{index + 1}</span>
        </div>
        <h3 className="text-2xl font-bold sm:text-3xl">{step.title}</h3>
        <p className="text-fg-muted text-base leading-relaxed sm:text-lg">{step.text}</p>
        <div className="flex flex-col gap-2">
          {step.points.map((point) => (
            <p key={point} className="text-fg-muted flex items-start gap-2 text-sm">
              <span aria-hidden="true" className="text-success">
                ✓
              </span>
              {point}
            </p>
          ))}
          {step.upcoming && (
            <p className="text-fg-muted flex flex-wrap items-center gap-2 text-sm">
              <Badge>Připravujeme</Badge>
              {step.upcoming}
            </p>
          )}
        </div>
      </div>
      {!desktop && <InlineVisual visual={step.visual} />}
    </motion.li>
  )
}

/** Mobilní ukázka pod textem kroku – běží jen, když je vidět. */
function InlineVisual({ visual: Visual }: { visual: ComponentType<StepVisualProps> }) {
  const ref = useRef<HTMLDivElement>(null)
  const visible = useInView(ref, { amount: 0.3 })
  return (
    <div
      ref={ref}
      aria-hidden="true"
      className="border-border bg-surface-raised/80 min-h-[300px] min-w-0 rounded-2xl border p-3 shadow-[0_30px_80px_-40px_var(--app-glow)] backdrop-blur sm:min-h-[340px] sm:p-4"
    >
      <Visual playing={visible} />
    </div>
  )
}

/** Ukázka vpravo: při změně kroku se plynule vymění. */
function Stage({ active }: { active: number }) {
  const Visual = STEPS[active].visual
  return (
    <div className="relative w-full">
      <div className="bg-glow absolute inset-12 -z-10 rounded-full blur-3xl" />
      <div className="border-border bg-surface-raised/80 rounded-2xl border p-5 shadow-[0_30px_80px_-40px_var(--app-glow)] backdrop-blur">
        <div className="mb-4 flex items-center justify-between">
          <span className="text-fg-subtle text-xs font-medium">
            Krok {active + 1} z {STEPS.length} · {STEPS[active].title}
          </span>
          <div className="flex gap-1.5">
            {STEPS.map((step, index) => (
              <span
                key={step.title}
                className={cn(
                  'h-1.5 rounded-full transition-all duration-500',
                  index === active ? 'bg-primary w-6' : 'bg-border w-1.5',
                )}
              />
            ))}
          </div>
        </div>
        <div className="relative h-[410px]">
          <AnimatePresence mode="wait">
            <motion.div
              key={active}
              initial={{ opacity: 0, y: 28, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -28, filter: 'blur(6px)' }}
              transition={{ duration: 0.45, ease: EASE_OUT }}
              className="absolute inset-0"
            >
              <Visual playing />
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </div>
  )
}

/**
 * Část „Jak to funguje“ vyprávěná rolováním: kroky se objevují jeden po druhém
 * a vpravo se k aktivnímu kroku přehrává animovaná ukázka toho, co krok udělá.
 */
export function HowItWorks() {
  const desktop = useMediaQuery(DESKTOP_QUERY)
  const [active, setActive] = useState(0)
  const onActive = useCallback((index: number) => setActive(index), [])

  return (
    <section
      aria-labelledby="jak-to-funguje"
      className="mx-auto max-w-6xl px-4 py-12 sm:py-16 lg:py-24"
    >
      <Reveal inView className="flex flex-col items-center gap-3 text-center">
        <h2 id="jak-to-funguje" className="text-3xl font-bold sm:text-4xl">
          Jak to funguje
        </h2>
        <p className="text-fg-muted max-w-xl">
          Tři kroky od cizího repozitáře k běžícímu projektu.
        </p>
      </Reveal>

      {/* grid-cols-1 = minmax(0, 1fr): dlouhý obsah ukázky nesmí roztáhnout stránku do šířky. */}
      <div className="mt-10 grid grid-cols-1 gap-12 sm:mt-12 lg:mt-0 lg:grid-cols-2 lg:gap-16">
        <div className="relative min-w-0">
          <ol className="flex flex-col gap-16 sm:gap-20 lg:gap-0">
            {STEPS.map((step, index) => (
              <StepBlock
                key={step.title}
                step={step}
                index={index}
                active={index === active}
                desktop={desktop}
                onActive={onActive}
              />
            ))}
          </ol>
        </div>
        {desktop && (
          <aside aria-hidden="true" className="relative">
            <div className="sticky top-16 flex h-[calc(100vh-4rem)] items-center">
              <Stage active={active} />
            </div>
          </aside>
        )}
      </div>
    </section>
  )
}
