import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'

import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { FormField } from '../components/ui/FormField'
import { AuthCard } from '../features/auth/AuthCard'
import { OAuthButtons } from '../features/auth/OAuthButtons'
import { AFTER_LOGIN_PATH } from '../features/auth/redirect'
import { useToast } from '../features/toast/useToast'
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
  const { showToast } = useToast()
  const navigate = useNavigate()

  const [form, setForm] = useState<RegisterForm>(EMPTY_FORM)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated' && !submitting) {
    return <Navigate to={AFTER_LOGIN_PATH} replace />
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
      showToast('Účet byl vytvořen. Vítejte!')
      navigate(AFTER_LOGIN_PATH, { replace: true })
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
    <AuthCard
      title="Registrace"
      subtitle="Vytvořte si účet a přidejte svůj první projekt."
      footer={
        <>
          Už máte účet?{' '}
          <Link to="/login" className="text-link font-medium hover:underline">
            Přihlaste se
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        {formError && <Alert variant="error">{formError}</Alert>}
        <OAuthButtons next={AFTER_LOGIN_PATH} />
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
        <Button type="submit" loading={submitting} className="w-full">
          {submitting ? 'Registruji…' : 'Vytvořit účet'}
        </Button>
      </form>
    </AuthCard>
  )
}
