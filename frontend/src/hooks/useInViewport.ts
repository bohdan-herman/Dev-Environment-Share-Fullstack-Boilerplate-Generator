import { useEffect, useState, type RefObject } from 'react'

/**
 * Je prvek alespoň částečně vidět? 3D scéna podle toho pozastaví vykreslování,
 * když ji uživatel odroluje mimo obrazovku (šetří procesor i baterii).
 */
export function useInViewport(ref: RefObject<Element | null>): boolean {
  const [visible, setVisible] = useState(true)

  useEffect(() => {
    const element = ref.current
    if (!element || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting))
    observer.observe(element)
    return () => observer.disconnect()
  }, [ref])

  return visible
}
