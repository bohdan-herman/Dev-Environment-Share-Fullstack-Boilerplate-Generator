import {
  motion,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
  useSpring,
} from 'motion/react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'

import { useMediaQuery } from '../../hooks/useMediaQuery'
import { buildPath, layoutOffset, pointAtY, readStops, type Point } from './flowGeometry'

interface Layout {
  width: number
  height: number
  stops: Point[]
}

/** Do jaké výšky okna (poměr) je čára při rolování vykreslená. */
const DRAW_LINE = 0.6

/**
 * Čára, která na úvodní stránce spojuje bloky (označené data-flow-stop).
 * Celá je naznačená jemně čárkovaně; při rolování se shora dolů vykresluje barevně,
 * uzly u bloků se rozsvěcují a konec čáry jemně září.
 *
 * Leží za obsahem (nepřekáží klikání) a zobrazuje se jen na širokých obrazovkách –
 * na mobilu jsou bloky přes celou šířku a čára by neměla kudy vést.
 * Při „Omezit pohyb“ je vykreslená celá hned.
 */
export function FlowLine() {
  const desktop = useMediaQuery('(min-width: 1024px)')
  const still = useReducedMotion() ?? false
  const id = useId()
  const box = useRef<HTMLDivElement>(null)
  const stops = useRef<Point[]>([])
  const boxTop = useRef(0)
  const [layout, setLayout] = useState<Layout | null>(null)

  const { scrollY } = useScroll()
  const smoothScroll = useSpring(scrollY, { stiffness: 140, damping: 28, mass: 0.4 })
  const reveal = useMotionValue(0)
  const headX = useMotionValue(0)
  const headY = useMotionValue(0)

  const draw = useCallback(
    (scroll: number) => {
      const points = stops.current
      if (points.length === 0) return
      const first = points[0].y
      const last = points[points.length - 1].y
      const y = still ? last : scroll + window.innerHeight * DRAW_LINE - boxTop.current
      const clamped = Math.min(Math.max(y, first), last)
      reveal.set(clamped)
      const head = pointAtY(points, clamped)
      headX.set(head.x)
      headY.set(head.y)
    },
    [still, reveal, headX, headY],
  )

  useMotionValueEvent(smoothScroll, 'change', draw)

  // Uzly se přeměří po načtení, po načtení písem a při změně velikosti okna či obsahu.
  // Pozice se berou z rozvržení stránky, takže animace bloků čáru neovlivní.
  useEffect(() => {
    if (!desktop) return
    const element = box.current
    const root = element?.parentElement
    if (!element || !root) return
    let timer: ReturnType<typeof setTimeout> | undefined
    const measure = () => {
      boxTop.current = layoutOffset(root, null).y
      stops.current = readStops(root)
      setLayout({ width: root.clientWidth, height: root.clientHeight, stops: stops.current })
      draw(smoothScroll.get())
    }
    const measureLater = () => {
      clearTimeout(timer)
      timer = setTimeout(measure, 150)
    }
    measure()
    void document.fonts?.ready.then(measure)
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measureLater)
    resize?.observe(root)
    window.addEventListener('resize', measureLater)
    return () => {
      clearTimeout(timer)
      resize?.disconnect()
      window.removeEventListener('resize', measureLater)
    }
  }, [desktop, draw, smoothScroll])

  const gradient = `${id}-gradient`
  const clip = `${id}-clip`
  const path = layout ? buildPath(layout.stops) : ''

  return (
    <div
      ref={box}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 -z-10 hidden lg:block"
    >
      {desktop && layout && layout.stops.length > 1 && (
        <svg width={layout.width} height={layout.height} className="absolute inset-0">
          <defs>
            <linearGradient
              id={gradient}
              gradientUnits="userSpaceOnUse"
              x1="0"
              y1={layout.stops[0].y}
              x2="0"
              y2={layout.stops[layout.stops.length - 1].y}
            >
              <stop offset="0" stopColor="var(--app-primary)" />
              <stop offset="0.5" stopColor="var(--app-accent)" />
              <stop offset="1" stopColor="var(--app-primary)" />
            </linearGradient>
            {/* Výřez: barevná čára je vidět jen do výšky, kam uživatel doroloval. */}
            <clipPath id={clip}>
              <motion.rect x={-40} y={0} width={layout.width + 80} height={reveal} />
            </clipPath>
          </defs>

          {/* Celá trasa – jemně čárkovaně. */}
          <path
            d={path}
            fill="none"
            stroke="var(--app-border)"
            strokeWidth={1.5}
            strokeDasharray="4 7"
          />
          {layout.stops.map((stop) => (
            <circle
              key={`${stop.x}-${stop.y}`}
              cx={stop.x}
              cy={stop.y}
              r={5}
              fill="var(--app-bg)"
              stroke="var(--app-border)"
              strokeWidth={1.5}
            />
          ))}

          {/* Už prošlá část – barevně, s rozsvícenými uzly. */}
          <g clipPath={`url(#${clip})`}>
            <path
              d={path}
              fill="none"
              stroke={`url(#${gradient})`}
              strokeWidth={2.5}
              strokeLinecap="round"
              style={{ filter: 'drop-shadow(0 0 6px var(--app-glow))' }}
            />
            {layout.stops.map((stop) => (
              <circle
                key={`${stop.x}-${stop.y}`}
                cx={stop.x}
                cy={stop.y}
                r={5.5}
                fill="var(--app-primary)"
                stroke="var(--app-bg)"
                strokeWidth={2}
              />
            ))}
          </g>

          {/* Zářící konec čáry. */}
          {!still && (
            <motion.circle
              cx={headX}
              cy={headY}
              r={4}
              fill="var(--app-accent)"
              style={{ filter: 'drop-shadow(0 0 8px var(--app-accent))' }}
            />
          )}
        </svg>
      )}
    </div>
  )
}
