import { createContext } from 'react'

export type ToastVariant = 'success' | 'error' | 'info'

export interface Toast {
  id: number
  message: string
  variant: ToastVariant
}

export interface ToastContextValue {
  toasts: Toast[]
  /** Zobrazí krátké oznámení, které samo zmizí. */
  showToast: (message: string, variant?: ToastVariant) => void
  dismissToast: (id: number) => void
}

export const ToastContext = createContext<ToastContextValue | null>(null)

/** Jak dlouho zůstane oznámení zobrazené (ms). */
export const TOAST_DURATION_MS = 5000
