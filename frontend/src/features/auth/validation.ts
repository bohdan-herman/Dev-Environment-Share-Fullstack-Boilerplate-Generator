/**
 * Kontrola formulářů na straně prohlížeče. Pravidla odpovídají backendu
 * (backend/app/core/security.py a backend/app/modules/auth/schemas.py),
 * uživatel tak vidí chybu hned a nemusí čekat na odpověď serveru.
 */

import { ApiError } from '../../api/client'

export type FieldErrors = Partial<Record<string, string>>

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const USERNAME_PATTERN = /^[A-Za-z0-9_.-]+$/
const PASSWORD_MAX_BYTES = 72

export function validateEmail(email: string): string | undefined {
  if (!email.trim()) return 'Zadejte e-mail.'
  if (!EMAIL_PATTERN.test(email.trim())) return 'Zadejte platný e-mail, např. jan@example.cz.'
}

export function validateUsername(username: string): string | undefined {
  const value = username.trim()
  if (!value) return 'Zadejte uživatelské jméno.'
  if (value.length < 3 || value.length > 30) return 'Jméno musí mít 3 až 30 znaků.'
  if (!USERNAME_PATTERN.test(value)) {
    return 'Použijte jen písmena bez diakritiky, číslice a znaky _ . -'
  }
}

export function validatePassword(password: string): string | undefined {
  if (!password) return 'Zadejte heslo.'
  if (password.length < 8) return 'Heslo musí mít alespoň 8 znaků.'
  if (new TextEncoder().encode(password).length > PASSWORD_MAX_BYTES) {
    return 'Heslo je příliš dlouhé.'
  }
  if (!/\p{L}/u.test(password)) return 'Heslo musí obsahovat alespoň jedno písmeno.'
  if (!/\d/.test(password)) return 'Heslo musí obsahovat alespoň jednu číslici.'
  if (password !== password.trim()) return 'Heslo nesmí začínat ani končit mezerou.'
}

/** Odstraní z objektu pole bez chyby. */
export function compactErrors(errors: FieldErrors): FieldErrors {
  return Object.fromEntries(Object.entries(errors).filter(([, message]) => message))
}

/**
 * Převede chybu z API na chyby jednotlivých polí formuláře:
 * - 422: details = [{ field: 'body.email', message }]
 * - 409: details = { field: 'email' } (obsazený e-mail nebo jméno)
 */
export function fieldErrorsFromApi(error: unknown): FieldErrors {
  if (!(error instanceof ApiError)) return {}

  if (error.status === 422) {
    const errors: FieldErrors = {}
    for (const detail of error.fieldErrors) {
      const field = detail.field.replace(/^body\./, '')
      errors[field] ??= detail.message
    }
    return errors
  }

  const details = error.details as { field?: string } | null
  if (error.status === 409 && details?.field) {
    return { [details.field]: error.message }
  }
  return {}
}

/** Zpráva pro chybu, která se netýká konkrétního pole. */
export function formErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'Něco se pokazilo. Zkuste to prosím znovu.'
}
