/** Hlášky pro chyby připojení GitHubu (server vrací /account?github_error=<kód>). */

const GITHUB_ERRORS: Record<string, string> = {
  github_linked_elsewhere: 'Tento účet GitHubu je už propojený s jiným uživatelem.',
  cancelled: 'Připojení GitHubu bylo zrušeno.',
  invalid_state: 'Platnost připojení vypršela. Zkuste to prosím znovu.',
  not_configured: 'Připojení GitHubu není na serveru nastavené.',
}

export function githubErrorMessage(code: string | null): string | null {
  if (!code) return null
  return GITHUB_ERRORS[code] ?? 'GitHub se nepodařilo připojit. Zkuste to prosím znovu.'
}
