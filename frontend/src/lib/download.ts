/** Uloží data jako soubor – stejně, jako by uživatel klikl na odkaz ke stažení. */
export function saveFile(content: Blob, name: string): void {
  const url = URL.createObjectURL(content)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  // Některé prohlížeče začnou číst až po kliknutí, adresa proto musí chvíli platit.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
