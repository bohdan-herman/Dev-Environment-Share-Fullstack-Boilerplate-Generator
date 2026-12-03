/** Hlášky pro chyby přihlášení přes GitHub/Google (server vrací ?oauth_error=<kód>). */

const OAUTH_ERRORS: Record<string, string> = {
  cancelled: 'Přihlášení bylo zrušeno.',
  invalid_state: 'Platnost přihlášení vypršela. Zkuste to prosím znovu.',
  provider_error: 'Přihlášení se nepodařilo dokončit. Zkuste to prosím znovu.',
  email_unverified:
    'Účet u poskytovatele nemá ověřený e-mail. Ověřte ho, nebo se zaregistrujte e-mailem.',
  account_disabled: 'Účet je zablokovaný.',
  not_configured: 'Tento způsob přihlášení není dostupný.',
  try_again: 'Přihlášení se nepodařilo. Zkuste to prosím znovu.',
}

/** Hláška pro kód chyby, se kterým server vrátil uživatele z přihlášení přes poskytovatele. */
export function oauthErrorMessage(code: string | null): string | null {
  if (!code) return null
  return OAUTH_ERRORS[code] ?? OAUTH_ERRORS.provider_error
}
