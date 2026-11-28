import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, type Location } from 'react-router'

import { FormField } from '../components/ui/FormField'
import { useAuth } from '../features/auth/useAuth'
import {
  compactErrors,
  formErrorMessage,
  validateEmail,
  type FieldErrors,
} from '../features/auth/validation'

/** Kam se vrátit po přihlášení – stránka, ze které ProtectedRoute uživatele poslal. */
function redirectTarget(location: Location): string {
  const from = (location.state as { from?: Location } | null)?.from
  return from ? `${from.pathname}${from.search}` : '/'
}

export function LoginPage() {
  const { status, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated' && !submitting) {
    return <Navigate to={redirectTarget(location)} replace />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const validation = compactErrors({
      email: validateEmail(email),
      password: password ? undefined : 'Zadejte heslo.',
    })
    setErrors(validation)
    if (Object.keys(validation).length > 0) return

    setSubmitting(true)
    try {
      await login({ email: email.trim(), password })
      navigate(redirectTarget(location), { replace: true })
    } catch (error) {
      setFormError(formErrorMessage(error))
      setSubmitting(false)
    }
  }

  return (
    <main className="mx-auto flex max-w-sm flex-col gap-6 px-4 py-12">
      <h1 className="text-2xl font-bold">Přihlášení</h1>

      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        {formError && (
          <p role="alert" className="bg-danger-bg text-danger rounded-lg px-3 py-2 text-sm">
            {formError}
          </p>
        )}
        <FormField
          label="E-mail"
          type="email"
          name="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email}
        />
        <FormField
          label="Heslo"
          type="password"
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
        />
        <button
          type="submit"
          disabled={submitting}
          className="bg-primary text-on-primary hover:bg-primary-hover rounded-lg px-4 py-2 font-medium disabled:opacity-60"
        >
          {submitting ? 'Přihlašuji…' : 'Přihlásit se'}
        </button>
      </form>

      <p className="text-fg-muted text-sm">
        Nemáte účet?{' '}
        <Link to="/register" className="text-link font-medium hover:underline">
          Zaregistrujte se
        </Link>
      </p>
    </main>
  )
}
