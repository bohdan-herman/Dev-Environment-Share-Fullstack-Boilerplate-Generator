import { describe, expect, it } from 'vitest'

import { ApiError } from '../../api/client'
import {
  compactErrors,
  fieldErrorsFromApi,
  formErrorMessage,
  validateEmail,
  validatePassword,
  validateUsername,
} from './validation'

describe('validateEmail', () => {
  it.each(['jan@example.cz', ' jan.novak@skola.cz ', 'a+b@c.io'])('přijme %s', (email) => {
    expect(validateEmail(email)).toBeUndefined()
  })

  it.each([
    ['', 'Zadejte e-mail.'],
    ['   ', 'Zadejte e-mail.'],
    ['jan', 'Zadejte platný e-mail'],
    ['jan@', 'Zadejte platný e-mail'],
    ['jan@example', 'Zadejte platný e-mail'],
    ['jan novak@example.cz', 'Zadejte platný e-mail'],
  ])('odmítne "%s"', (email, message) => {
    expect(validateEmail(email)).toContain(message)
  })
})

describe('validateUsername', () => {
  it.each(['jan', 'Jan_Novak', 'jan.novak-2', 'a'.repeat(30)])('přijme %s', (username) => {
    expect(validateUsername(username)).toBeUndefined()
  })

  it.each([
    ['', 'Zadejte uživatelské jméno.'],
    ['ab', '3 až 30 znaků'],
    ['a'.repeat(31), '3 až 30 znaků'],
    ['jan novák', 'bez diakritiky'],
    ['jan@novak', 'bez diakritiky'],
  ])('odmítne "%s"', (username, message) => {
    expect(validateUsername(username)).toContain(message)
  })
})

describe('validatePassword', () => {
  it.each(['Heslo123', 'abcdefg1', 'Příliš123žluťoučký', 'x'.repeat(71) + '1'])(
    'přijme %s',
    (password) => {
      expect(validatePassword(password)).toBeUndefined()
    },
  )

  it.each([
    ['', 'Zadejte heslo.'],
    ['Ab1', 'alespoň 8 znaků'],
    ['abcdefgh', 'číslici'],
    ['12345678', 'písmeno'],
    [' Heslo123', 'mezerou'],
    ['x'.repeat(72) + '1', 'příliš dlouhé'],
    ['ř'.repeat(36) + '1', 'příliš dlouhé'],
  ])('odmítne "%s"', (password, message) => {
    expect(validatePassword(password)).toContain(message)
  })
})

describe('chyby z API', () => {
  it('validační chybu 422 rozdělí podle polí', () => {
    const error = new ApiError(422, 'validation_error', 'Neplatná data', [
      { field: 'body.email', message: 'Špatný e-mail' },
      { field: 'body.password', message: 'Slabé heslo' },
    ])

    expect(fieldErrorsFromApi(error)).toEqual({
      email: 'Špatný e-mail',
      password: 'Slabé heslo',
    })
  })

  it('konflikt 409 přiřadí k poli z details', () => {
    const error = new ApiError(409, 'email_taken', 'E-mail je obsazený.', { field: 'email' })

    expect(fieldErrorsFromApi(error)).toEqual({ email: 'E-mail je obsazený.' })
  })

  it('jiné chyby k polím nepřiřadí', () => {
    expect(fieldErrorsFromApi(new ApiError(500, 'internal_error', 'Chyba'))).toEqual({})
    expect(fieldErrorsFromApi(new Error('x'))).toEqual({})
  })

  it('formErrorMessage vrátí zprávu z API nebo obecnou zprávu', () => {
    expect(formErrorMessage(new ApiError(401, 'invalid_credentials', 'Špatné heslo.'))).toBe(
      'Špatné heslo.',
    )
    expect(formErrorMessage(new Error('x'))).toContain('Něco se pokazilo')
  })

  it('compactErrors odstraní prázdné hodnoty', () => {
    expect(compactErrors({ email: undefined, password: 'Chyba' })).toEqual({ password: 'Chyba' })
  })
})
