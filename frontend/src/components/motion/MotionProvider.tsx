import { MotionConfig } from 'motion/react'
import type { ReactNode } from 'react'

/**
 * Společné nastavení animací: když má uživatel v systému zapnuté „Omezit pohyb“,
 * animace pohybu se vypnou a zůstane jen jemné prolnutí.
 */
export function MotionProvider({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>
}
