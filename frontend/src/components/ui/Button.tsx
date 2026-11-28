import type { ButtonHTMLAttributes } from 'react'

import { buttonClasses, type ButtonSize, type ButtonVariant } from './buttonStyles'
import { Spinner } from './Spinner'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  /** Probíhá akce – tlačítko je zablokované a ukazuje kolečko. */
  loading?: boolean
}

/**
 * Tlačítko. Výchozí typ je "button" (ne "submit"), aby omylem neodesílalo formulář.
 * Pro odkaz vzhledu tlačítka použijte buttonClasses() z buttonStyles.ts.
 */
export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  type = 'button',
  className,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={buttonClasses(variant, size, className)}
      {...props}
    >
      {loading && <Spinner size="sm" label="Probíhá akce…" />}
      {children}
    </button>
  )
}
