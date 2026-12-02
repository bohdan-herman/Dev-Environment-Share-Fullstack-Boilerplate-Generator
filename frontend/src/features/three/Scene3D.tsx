import { lazy, Suspense, useRef, useState } from 'react'

import { useInViewport } from '../../hooks/useInViewport'
import { useIsDark } from '../../hooks/useIsDark'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import { cn } from '../../lib/cn'
import { supportsWebGL } from './webgl'

// three.js je velká knihovna – načte se až se scénou, ne s celou aplikací.
const DevEnvScene = lazy(() => import('./DevEnvScene'))

/** Náhrada 3D scény (bez WebGL, během načítání): zářící koule se dvěma drahami. */
function StaticOrb() {
  return (
    <div className="absolute inset-0 grid place-items-center">
      <div className="relative size-48 sm:size-56">
        <div className="border-border absolute inset-0 scale-x-[1.6] rotate-[18deg] rounded-full border" />
        <div className="border-border absolute inset-6 scale-x-[1.5] -rotate-[24deg] rounded-full border" />
        <div className="from-primary to-accent absolute inset-14 rounded-3xl bg-gradient-to-br opacity-90 shadow-[0_0_80px_var(--app-glow)]" />
      </div>
    </div>
  )
}

interface Scene3DProps {
  className?: string
  compact?: boolean
}

/**
 * Dekorativní 3D scéna se zářivým pozadím. Pro čtečky obrazovky je skrytá.
 * Respektuje „Omezit pohyb“ (vykreslí jen statický snímek) a mimo obrazovku se pozastaví.
 */
export function Scene3D({ className, compact = false }: Scene3DProps) {
  const container = useRef<HTMLDivElement>(null)
  const [webgl] = useState(supportsWebGL)
  const dark = useIsDark()
  const still = usePrefersReducedMotion()
  const visible = useInViewport(container)
  // Než scéna vykreslí první snímek, je vidět statická náhrada; pak se scéna plynule prolne.
  const [ready, setReady] = useState(false)

  return (
    <div ref={container} aria-hidden="true" className={cn('relative', className)}>
      {/* Měkká záře za scénou. */}
      <div className="bg-glow absolute inset-[15%] rounded-full blur-3xl" />
      {(!webgl || !ready) && <StaticOrb />}
      {webgl && (
        <Suspense fallback={null}>
          <div
            className={cn(
              'absolute inset-0 transition-[opacity,transform] duration-1000 ease-out',
              ready ? 'scale-100 opacity-100' : 'scale-95 opacity-0',
            )}
          >
            <DevEnvScene
              dark={dark}
              still={still}
              paused={!visible}
              compact={compact}
              onReady={() => setReady(true)}
            />
          </div>
        </Suspense>
      )}
    </div>
  )
}
