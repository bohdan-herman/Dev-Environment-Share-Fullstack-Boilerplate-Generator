import { motion } from 'motion/react'
import { Link } from 'react-router'

import { Backdrop } from '../components/Backdrop'
import { ArrowRightIcon } from '../components/icons'
import { EASE_OUT } from '../components/motion/easing'
import { Reveal, Stagger, StaggerItem } from '../components/motion/Reveal'
import { TypewriterHeading, type TypewriterLine } from '../components/motion/TypewriterHeading'
import { buttonClasses } from '../components/ui/buttonStyles'
import { useAuth } from '../features/auth/useAuth'
import { HowItWorks } from '../features/home/HowItWorks'
import { FlowLine } from '../features/home/FlowLine'
import { Scene3D } from '../features/three/Scene3D'

/** Ukázka toho, co aplikace zjistí z odkazu (řádky v okně terminálu). */
const TERMINAL_LINES: Array<{ mark: string; tone: string; label: string; value: string }> = [
  { mark: '✓', tone: 'text-success', label: 'Repozitář ověřen', value: 'veřejný · MIT' },
  { mark: '✓', tone: 'text-success', label: 'Metadata', value: 'Python · ★ 42 · větev main' },
  { mark: '✓', tone: 'text-success', label: 'Struktura', value: '24 souborů ve 6 složkách' },
  {
    mark: '✓',
    tone: 'text-success',
    label: 'Klíčové soubory',
    value: 'README.md · requirements.txt · Dockerfile',
  },
  {
    mark: '✓',
    tone: 'text-success',
    label: 'AI konfigurace',
    value: 'docker-compose.yml · .env.example',
  },
]

/** Nadpis úvodu po řádcích – prostřední řádek má barevný přechod. */
const HEADLINE: TypewriterLine[] = [
  { text: 'Spusťte cizí projekt' },
  { text: 'bez zdlouhavého', className: 'text-gradient' },
  { text: 'nastavování' },
]

function HeroActions() {
  const { status } = useAuth()

  if (status === 'authenticated') {
    return (
      <>
        <Link to="/projects/new" className={buttonClasses('primary', 'lg')}>
          Přidat projekt
          <ArrowRightIcon className="size-4" />
        </Link>
        <Link to="/projects" className={buttonClasses('secondary', 'lg')}>
          Moje projekty
        </Link>
      </>
    )
  }

  return (
    <>
      <Link to="/register" className={buttonClasses('primary', 'lg')}>
        Začít zdarma
        <ArrowRightIcon className="size-4" />
      </Link>
      <Link to="/login" className={buttonClasses('secondary', 'lg')}>
        Mám účet
      </Link>
    </>
  )
}

function Hero() {
  return (
    <section className="relative isolate -mt-16 overflow-hidden pt-16">
      <Backdrop />
      <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-4 px-4 pt-10 pb-6 sm:gap-8 sm:pt-14 sm:pb-10 lg:grid-cols-[1.05fr_1fr] lg:pt-20 lg:pb-16">
        <div
          data-flow-stop="left"
          className="flex flex-col items-center gap-6 text-center lg:items-start lg:text-left"
        >
          <TypewriterHeading
            lines={HEADLINE}
            className="max-w-2xl text-[2rem] leading-[1.05] font-bold min-[400px]:text-4xl sm:text-5xl lg:text-6xl"
          />
          <Reveal as="p" delay={0.16} className="text-fg-muted max-w-xl text-lg">
            Vložte odkaz na repozitář. Umělá inteligence ho popíše a připraví konfiguraci, se kterou
            ho spustíte v Dockeru.
          </Reveal>
          <Reveal
            delay={0.24}
            className="flex w-full flex-col gap-3 min-[420px]:w-auto min-[420px]:flex-row min-[420px]:flex-wrap min-[420px]:justify-center lg:justify-start"
          >
            <HeroActions />
          </Reveal>
        </div>

        <motion.div
          initial={{ opacity: 0, scale: 0.92 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 1.1, delay: 0.15, ease: EASE_OUT }}
        >
          <Scene3D className="h-[280px] sm:h-[380px] lg:h-[520px]" />
        </motion.div>
      </div>
    </section>
  )
}

/** Okno terminálu, ve kterém se postupně „vypíše“, co aplikace z odkazu zjistí. */
function TerminalPreview() {
  return (
    <div className="border-border bg-surface-raised/80 overflow-hidden rounded-2xl border shadow-[0_30px_80px_-40px_var(--app-glow)] backdrop-blur">
      <div className="border-border flex items-center gap-2 border-b px-4 py-3">
        <span className="size-3 rounded-full bg-[#ff5f57]" />
        <span className="size-3 rounded-full bg-[#febc2e]" />
        <span className="size-3 rounded-full bg-[#28c840]" />
        <span className="text-fg-subtle ml-3 font-mono text-xs">devshare — nový projekt</span>
      </div>
      <Stagger inView className="flex flex-col gap-2.5 p-5 font-mono text-[13px] leading-relaxed">
        <StaggerItem className="text-fg">
          <span className="text-link">→</span> github.com/demo/fastapi-todo
        </StaggerItem>
        {TERMINAL_LINES.map((line) => (
          <StaggerItem key={line.label} className="flex flex-wrap gap-x-2">
            <span className={line.tone}>{line.mark}</span>
            <span className="text-fg">{line.label}</span>
            <span className="text-fg-subtle">{line.value}</span>
          </StaggerItem>
        ))}
        <StaggerItem className="text-fg-subtle">
          <span className="text-link">$</span>{' '}
          <span className="bg-fg-muted animate-caret inline-block h-4 w-2 align-middle" />
        </StaggerItem>
      </Stagger>
    </div>
  )
}

function PreviewSection() {
  return (
    <section className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-8 px-4 py-12 sm:py-16 md:grid-cols-2 lg:gap-10">
      <Reveal inView className="flex flex-col gap-4">
        <p className="text-link text-sm font-semibold tracking-wide uppercase">
          Od odkazu ke konfiguraci
        </p>
        <h2 className="text-3xl font-bold sm:text-4xl">Repozitář přečteme za vás</h2>
        <p className="text-fg-muted text-lg">
          Po vložení odkazu aplikace ověří, že repozitář existuje a je veřejný, načte jeho popis,
          licenci a strukturu a uloží klíčové soubory. Z nich pak umělá inteligence připraví popis
          projektu a konfiguraci pro Docker.
        </p>
      </Reveal>
      <Reveal inView delay={0.1} data-flow-stop="right">
        <TerminalPreview />
      </Reveal>
    </section>
  )
}

/** Úvodní stránka – co platforma dělá a jak začít. */
export function HomePage() {
  return (
    <main className="relative isolate flex flex-col">
      <FlowLine />
      <Hero />
      <PreviewSection />
      <HowItWorks />
    </main>
  )
}
