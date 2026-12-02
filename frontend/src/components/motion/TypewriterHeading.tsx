import { useEffect, useState } from 'react'

import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import { cn } from '../../lib/cn'

export interface TypewriterLine {
  text: string
  className?: string
}

interface TypewriterHeadingProps {
  lines: TypewriterLine[]
  className?: string
  /** Prodleva před začátkem psaní (ms). */
  startDelay?: number
  /** Průměrná doba napsání jednoho znaku (ms). */
  charDelay?: number
  /** Pauza na konci řádku (ms) – jako když programátor odentruje. */
  lineDelay?: number
}

/** Délka pauzy před n-tým znakem: mírně nepravidelná, aby psaní působilo lidsky. */
function delayFor(index: number, charDelay: number): number {
  const jitter = [0.6, 1.3, 0.9, 1.6, 0.8, 1.1, 0.7, 1.4][index % 8]
  return charDelay * jitter
}

/**
 * Nadpis h1, který se „napíše“ znak po znaku s blikajícím kurzorem jako v editoru kódu.
 *
 * - Celý text je od začátku v DOM (neviditelně), takže se stránka při psaní nehýbe.
 * - Čtečka obrazovky čte celý nadpis najednou (skrytý text), animace je pro ni skrytá.
 * - Při „Omezit pohyb“ se text zobrazí hned celý.
 */
export function TypewriterHeading({
  lines,
  className,
  startDelay = 350,
  charDelay = 55,
  lineDelay = 280,
}: TypewriterHeadingProps) {
  const reducedMotion = usePrefersReducedMotion()
  const total = lines.reduce((sum, line) => sum + line.text.length, 0)
  const [typed, setTyped] = useState(0)
  const shown = reducedMotion ? total : typed

  useEffect(() => {
    if (reducedMotion || typed >= total) return
    // Konec řádku = delší pauza před prvním znakem dalšího řádku.
    let lineEnd = 0
    const atLineStart =
      typed > 0 &&
      lines.some((line) => {
        lineEnd += line.text.length
        return lineEnd === typed
      })
    const wait =
      typed === 0 ? startDelay : delayFor(typed, charDelay) + (atLineStart ? lineDelay : 0)
    const timer = setTimeout(() => setTyped((count) => count + 1), wait)
    return () => clearTimeout(timer)
  }, [typed, total, reducedMotion, lines, startDelay, charDelay, lineDelay])

  const done = shown >= total
  // Index prvního znaku každého řádku v celém textu.
  const starts = lines.map((_, index) =>
    lines.slice(0, index).reduce((sum, line) => sum + line.text.length, 0),
  )

  return (
    <h1 className={className}>
      <span className="sr-only">{lines.map((line) => line.text).join(' ')}</span>
      <span aria-hidden="true">
        {lines.map((line, index) => {
          const start = starts[index]
          const end = start + line.text.length
          const visible = Math.max(0, Math.min(line.text.length, shown - start))
          // Kurzor je na řádku, který se právě píše (po dopsání zůstane na posledním).
          const hasCaret = done ? index === lines.length - 1 : shown >= start && shown < end
          return (
            <span key={index} className={cn('block', line.className)}>
              {line.text.slice(0, visible)}
              {hasCaret && <Caret blinking={done} />}
              <span className="invisible">{line.text.slice(visible)}</span>
            </span>
          )
        })}
      </span>
    </h1>
  )
}

/** Kurzor editoru: při psaní svítí, po dopsání bliká. */
function Caret({ blinking }: { blinking: boolean }) {
  return (
    <span
      className={cn(
        'bg-primary ml-[0.04em] inline-block h-[0.9em] w-[0.08em] translate-y-[0.1em] rounded-full',
        blinking && 'animate-caret',
      )}
    />
  )
}
