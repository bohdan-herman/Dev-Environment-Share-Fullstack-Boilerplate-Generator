import { useId, type InputHTMLAttributes } from 'react'

interface FormFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  hint?: string
}

/**
 * Pole formuláře s popiskem, nápovědou a chybou.
 * Chyba je s polem propojená přes aria-describedby, takže ji přečte i čtečka obrazovky.
 * Plnohodnotné UI komponenty vzniknou v etapě 24.
 */
export function FormField({ label, error, hint, id, className, ...inputProps }: FormFieldProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const hintId = `${inputId}-hint`
  const errorId = `${inputId}-error`
  const describedBy = [hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={inputId} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={`bg-surface-raised text-fg placeholder:text-fg-subtle focus:ring-focus rounded-lg border px-3 py-2 outline-none focus:ring-2 disabled:opacity-60 ${
          error ? 'border-danger' : 'border-border'
        } ${className ?? ''}`}
        {...inputProps}
      />
      {hint && !error && (
        <p id={hintId} className="text-fg-subtle text-xs">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="text-danger text-sm">
          {error}
        </p>
      )}
    </div>
  )
}
