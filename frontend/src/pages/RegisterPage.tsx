import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'

import { FormField } from '../components/ui/FormField'
import { useAuth } from '../features/auth/useAuth'
import {
  compactErrors,
  fieldErrorsFromApi,
  formErrorMessage,
  validateEmail,
  validatePassword,
  validateUsername,
  type FieldErrors,
} from '../features/auth/validation'

interface RegisterForm {
  email: string
  username: string
  password: string
  passwordConfirm: string
}

const EMPTY_FORM: RegisterForm = { email: '', username: '', password: '', passwordConfirm: '' }

function validate(form: RegisterForm): FieldErrors {
  return compactErrors({
    email: validateEmail(form.email),
    username: validateUsername(form.username),
    password: validatePassword(form.password),
    passwordConfirm: form.passwordConfirm !== form.password ? 'Hesla se neshodují.' : undefined,
  })
}

export function RegisterPage() {
  const { status, register } = useAuth()
  const navigate = useNavigate()

  const [form, setForm] = useState<RegisterForm>(EMPTY_FORM)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated' && !submitting) {
    return <Navigate to="/" replace />
  }

  function update(field: keyof RegisterForm) {
    return (event: ChangeEvent<HTMLInputElement>) =>
      setForm((current) => ({ ...current, [field]: event.target.value }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const validation = validate(form)
    setErrors(validation)
    if (Object.keys(validation).length > 0) return

    setSubmitting(true)
    try {
      await register({
        email: form.email.trim(),
        username: form.username.trim(),
        password: form.password,
      })
      navigate('/', { replace: true })
    } catch (error) {
      const serverErrors = fieldErrorsFromApi(error)
      if (Object.keys(serverErrors).length > 0) {
        setErrors(serverErrors)
      } else {
        setFormError(formErrorMessage(error))
      }
      setSubmitting(false)
    }
  }

  return (
    <main className="mx-auto flex max-w-sm flex-col gap-6 px-4 py-12">
      <h1 className="text-2xl font-bold">Registrace</h1>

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
          value={form.email}
          onChange={update('email')}
          error={errors.email}
        />
        <FormField
          label="Uživatelské jméno"
          name="username"
          autoComplete="username"
          value={form.username}
          onChange={update('username')}
          error={errors.username}
          hint="3–30 znaků: písmena bez diakritiky, číslice, _ . -"
        />
        <FormField
          label="Heslo"
          type="password"
          name="password"
          autoComplete="new-password"
          value={form.password}
          onChange={update('password')}
          error={errors.password}
          hint="Alespoň 8 znaků, písmeno a číslice."
        />
        <FormField
          label="Heslo znovu"
          type="password"
          name="passwordConfirm"
          autoComplete="new-password"
          value={form.passwordConfirm}
          onChange={update('passwordConfirm')}
          error={errors.passwordConfirm}
        />
        <button
          type="submit"
          disabled={submitting}
          className="bg-primary text-on-primary hover:bg-primary-hover rounded-lg px-4 py-2 font-medium disabled:opacity-60"
        >
          {submitting ? 'Registruji…' : 'Vytvořit účet'}
        </button>
      </form>

      <p className="text-fg-muted text-sm">
        Už máte účet?{' '}
        <Link to="/login" className="text-link font-medium hover:underline">
          Přihlaste se
        </Link>
      </p>
    </main>
  )
}
