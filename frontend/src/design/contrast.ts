/** Výpočet kontrastu barev podle WCAG 2.1 (https://www.w3.org/TR/WCAG21/#dfn-contrast-ratio). */

function channel(value: number): number {
  const c = value / 255
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

/** Relativní jas barvy zapsané jako #rrggbb. */
export function luminance(hex: string): number {
  const match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex)
  if (!match) throw new Error(`Neplatná barva: ${hex}`)
  const [r, g, b] = match.slice(1).map((part) => channel(parseInt(part, 16)))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** Kontrastní poměr dvou barev (1 až 21). */
export function contrastRatio(foreground: string, background: string): number {
  const [lighter, darker] = [luminance(foreground), luminance(background)].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}

/** Vytáhne proměnné --app-* z bloku CSS se zadaným selektorem (např. ":root", ".dark"). */
export function readTokens(css: string, selector: string): Record<string, string> {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const block = new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`).exec(css)
  if (!block) throw new Error(`V CSS chybí blok ${selector}`)
  const tokens: Record<string, string> = {}
  for (const [, name, value] of block[1].matchAll(/--app-([\w-]+):\s*([^;]+);/g)) {
    tokens[name] = value.trim()
  }
  return tokens
}
