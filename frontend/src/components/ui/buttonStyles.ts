import { cn } from '../../lib/cn'

export type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'ghost'
export type ButtonSize = 'sm' | 'md' | 'lg'

const BASE =
  'relative inline-flex items-center justify-center gap-2 rounded-lg font-medium ' +
  'transition-[background-color,border-color,box-shadow,transform,color] duration-200 ' +
  'active:scale-[0.97] disabled:pointer-events-none disabled:opacity-60'

const VARIANTS: Record<ButtonVariant, string> = {
  // Hlavní tlačítko: záře pod tlačítkem a při najetí přes něj přejede odlesk.
  primary:
    'isolate overflow-hidden bg-primary text-on-primary shadow-[0_8px_24px_-10px_var(--app-glow)] ' +
    'hover:-translate-y-px hover:bg-primary-hover hover:shadow-[0_12px_32px_-8px_var(--app-glow)] ' +
    'before:absolute before:inset-y-0 before:left-0 before:-z-10 before:w-1/3 before:opacity-0 ' +
    'before:bg-gradient-to-r before:from-transparent before:via-white/35 before:to-transparent ' +
    'hover:before:opacity-100 hover:before:animate-shine',
  secondary:
    'border border-border bg-surface-raised/70 text-fg backdrop-blur ' +
    'hover:-translate-y-px hover:border-fg-subtle/50 hover:bg-surface',
  danger: 'border border-danger bg-surface-raised text-danger hover:bg-danger-bg',
  ghost: 'text-link hover:bg-surface',
}

const SIZES: Record<ButtonSize, string> = {
  sm: 'px-3 py-1.5 text-sm',
  md: 'px-4 py-2',
  lg: 'px-6 py-3 text-base',
}

/** Třídy tlačítka – použitelné i pro odkaz, který má vypadat jako tlačítko. */
export function buttonClasses(
  variant: ButtonVariant = 'primary',
  size: ButtonSize = 'md',
  className?: string,
): string {
  return cn(BASE, VARIANTS[variant], SIZES[size], className)
}
