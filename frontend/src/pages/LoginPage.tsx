import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, type Location } from 'react-router'

import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { FormField } from '../components/ui/FormField'
import { AuthCard } from '../features/auth/AuthCard'
import { OAuthButtons } from '../features/auth/OAuthButtons'
import { oauthErrorMessage } from '../features/auth/oauthErrors'
import { AFTER_LOGIN_PATH } from '../features/auth/redirect'
import { useToast } from '../features/toast/useToast'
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
  // Bez cílové stránky jde uživatel rovnou na své projekty.
  return from ? `${from.pathname}${from.search}` : AFTER_LOGIN_PATH
}

export function LoginPage() {
  const { status, login } = useAuth()
  const { showToast } = useToast()
  const navigate = useNavigate()
  const location = useLocation()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  // Návrat z přihlášení přes GitHub/Google s chybou (?oauth_error=…).
  const [formError, setFormError] = useState<string | null>(() =>
    oauthErrorMessage(new URLSearchParams(location.search).get('oauth_error')),
  )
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
      showToast('Přihlášení proběhlo úspěšně.')
      navigate(redirectTarget(location), { replace: true })
    } catch (error) {
      setFormError(formErrorMessage(error))
      setSubmitting(false)
    }
  }

  return (
    <AuthCard
      title="Přihlášení"
      subtitle="Vítejte zpět! Přihlaste se ke svému účtu."
      footer={
        <>
          Nemáte účet?{' '}
          <Link to="/register" className="text-link font-medium hover:underline">
            Zaregistrujte se
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        {formError && <Alert variant="error">{formError}</Alert>}
        <OAuthButtons next={redirectTarget(location)} />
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
        <Button type="submit" loading={submitting} className="w-full">
          {submitting ? 'Přihlašuji…' : 'Přihlásit se'}
        </Button>
      </form>
    </AuthCard>
  )
}
