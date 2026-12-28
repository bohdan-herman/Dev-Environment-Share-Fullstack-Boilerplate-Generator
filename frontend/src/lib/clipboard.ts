/** Zkopíruje text do schránky. Vrací false, když to prohlížeč nedovolí (např. bez HTTPS). */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}
