/** Přechod prohlížeče na jinou adresu (mimo aplikaci, např. přihlášení na GitHubu). */
export const browser = {
  goTo(url: string): void {
    window.location.assign(url)
  },
}
