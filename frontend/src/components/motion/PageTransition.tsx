import { motion } from 'motion/react'
import type { ReactNode } from 'react'

import { EASE_OUT } from './easing'

/** Obsah nové stránky plynule vyjede a zprůhlední se (klíčem je adresa stránky). */
export function PageTransition({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: EASE_OUT }}
    >
      {children}
    </motion.div>
  )
}
