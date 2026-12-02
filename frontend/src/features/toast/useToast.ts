import { useContext } from 'react'

import { ToastContext, type ToastContextValue } from './toastContext'

/** Přístup k oznámením. Použitelné jen uvnitř <ToastProvider>. */
export function useToast(): ToastContextValue {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast() lze použít jen uvnitř <ToastProvider>.')
  return context
}
