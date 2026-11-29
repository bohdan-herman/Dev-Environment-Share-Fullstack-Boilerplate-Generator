import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import {
  TOAST_DURATION_MS,
  ToastContext,
  type Toast,
  type ToastContextValue,
  type ToastVariant,
} from './toastContext'

const STYLES: Record<ToastVariant, string> = {
  success: 'border-success/40 bg-success-bg text-success',
  error: 'border-danger/40 bg-danger-bg text-danger',
  info: 'border-border bg-surface-raised text-fg',
}

const ICONS: Record<ToastVariant, string> = { success: '✓', error: '!', info: 'i' }

/**
 * Oznámení po akcích (projekt přidán, smazán…). Zobrazují se vpravo dole (na mobilu dole)
 * a čtečka obrazovky je přečte díky aria-live.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(1)
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>())

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
    clearTimeout(timers.current.get(id))
    timers.current.delete(id)
  }, [])

  const showToast = useCallback(
    (message: string, variant: ToastVariant = 'success') => {
      const id = nextId.current++
      // Nejvýše tři oznámení najednou – nejstarší zmizí.
      setToasts((current) => [...current.slice(-2), { id, message, variant }])
      timers.current.set(
        id,
        setTimeout(() => dismissToast(id), TOAST_DURATION_MS),
      )
    },
    [dismissToast],
  )

  // Při odchodu z aplikace zrušit všechny časovače.
  useEffect(() => {
    const active = timers.current
    return () => active.forEach((timer) => clearTimeout(timer))
  }, [])

  const value = useMemo<ToastContextValue>(
    () => ({ toasts, showToast, dismissToast }),
    [toasts, showToast, dismissToast],
  )

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Oznámení"
        role="region"
        className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-stretch gap-2 sm:inset-x-auto sm:right-4 sm:w-96"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role={toast.variant === 'error' ? 'alert' : 'status'}
            className={cn(
              'animate-toast-in pointer-events-auto flex items-start gap-3 rounded-lg border px-4 py-3 text-sm shadow-lg backdrop-blur',
              STYLES[toast.variant],
            )}
          >
            <span aria-hidden="true" className="font-bold">
              {ICONS[toast.variant]}
            </span>
            <p className="flex-1">{toast.message}</p>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              aria-label="Zavřít oznámení"
              className="-m-1 rounded p-1 opacity-70 hover:opacity-100"
            >
              <span aria-hidden="true">✕</span>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
