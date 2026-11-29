import { motion, type HTMLMotionProps, type Variants } from 'motion/react'

import { EASE_OUT } from './easing'

const ELEMENTS = {
  div: motion.div,
  section: motion.section,
  ul: motion.ul,
  ol: motion.ol,
  li: motion.li,
  p: motion.p,
  h1: motion.h1,
}

type RevealTag = keyof typeof ELEMENTS

type RevealProps = Omit<HTMLMotionProps<'div'>, 'ref'> & {
  as?: RevealTag
  /** Zpoždění v sekundách. */
  delay?: number
  /** O kolik pixelů prvek vyjede zespodu. */
  y?: number
  /** Animovat až ve chvíli, kdy prvek doroluje na obrazovku (jinak hned po načtení). */
  inView?: boolean
}

/** Prvek se objeví vyjetím zespodu a zprůhledněním. */
export function Reveal({ as = 'div', delay = 0, y = 18, inView = false, ...props }: RevealProps) {
  const Element = ELEMENTS[as] as typeof motion.div
  const visible = { opacity: 1, y: 0, filter: 'blur(0px)' }
  return (
    <Element
      initial={{ opacity: 0, y, filter: 'blur(6px)' }}
      {...(inView
        ? { whileInView: visible, viewport: { once: true, amount: 0.2 } }
        : { animate: visible })}
      transition={{ duration: 0.7, delay, ease: EASE_OUT }}
      {...props}
    />
  )
}

const CONTAINER: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.08, delayChildren: 0.05 } },
}

const ITEM: Variants = {
  hidden: { opacity: 0, y: 20, scale: 0.98 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.55, ease: EASE_OUT } },
}

type StaggerProps = Omit<HTMLMotionProps<'div'>, 'ref'> & {
  as?: RevealTag
  /** Spustit při dorolování na obrazovku (jinak hned). */
  inView?: boolean
}

/** Seznam, jehož položky (StaggerItem) se objevují postupně jedna po druhé. */
export function Stagger({ as = 'div', inView = false, ...props }: StaggerProps) {
  const Element = ELEMENTS[as] as typeof motion.div
  return (
    <Element
      variants={CONTAINER}
      initial="hidden"
      {...(inView
        ? { whileInView: 'show', viewport: { once: true, amount: 0.15 } }
        : { animate: 'show' })}
      {...props}
    />
  )
}

export function StaggerItem({ as = 'div', ...props }: Omit<StaggerProps, 'inView'>) {
  const Element = ELEMENTS[as] as typeof motion.div
  return <Element variants={ITEM} {...props} />
}
