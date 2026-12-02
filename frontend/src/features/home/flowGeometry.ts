/**
 * Geometrie spojovací čáry na úvodní stránce. Čára vede shora dolů přes „zastávky“ –
 * bloky označené atributem data-flow-stop ("left" = vlevo od bloku, "right" = vpravo).
 * Mezi zastávkami tvoří plynulé esíčko (kubická Bézierova křivka se svislými tečnami).
 */

export interface Point {
  x: number
  y: number
}

/** Mezera mezi uzlem čáry a blokem (px). */
const GAP = 32
/** Nejmenší vzdálenost uzlu od okraje (px). */
const EDGE = 20

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max)

/** SVG cesta přes všechny body (body seřazené shora dolů). */
export function buildPath(points: Point[]): string {
  if (points.length === 0) return ''
  const [first, ...rest] = points
  let d = `M ${first.x} ${first.y}`
  let previous = first
  for (const point of rest) {
    const middle = (point.y - previous.y) / 2
    d += ` C ${previous.x} ${previous.y + middle} ${point.x} ${point.y - middle} ${point.x} ${point.y}`
    previous = point
  }
  return d
}

/** Svislý průběh jednoho úseku (0–1) pro parametr t – odpovídá kontrolním bodům v buildPath. */
const curveY = (t: number) => 1.5 * t * (1 - t) + t ** 3
/** Vodorovný průběh jednoho úseku (0–1). */
const curveX = (t: number) => 3 * t ** 2 - 2 * t ** 3

/** Bod na čáře v dané výšce – kam až je čára vykreslená (pro zářící „hlavu“). */
export function pointAtY(points: Point[], y: number): Point {
  if (points.length === 0) return { x: 0, y }
  if (y <= points[0].y) return points[0]
  for (let index = 1; index < points.length; index++) {
    const to = points[index]
    if (y > to.y) continue
    const from = points[index - 1]
    const target = (y - from.y) / Math.max(to.y - from.y, 1)
    // curveY je rostoucí – parametr t najdeme půlením intervalu.
    let low = 0
    let high = 1
    for (let step = 0; step < 24; step++) {
      const middle = (low + high) / 2
      if (curveY(middle) < target) low = middle
      else high = middle
    }
    return { x: from.x + (to.x - from.x) * curveX((low + high) / 2), y }
  }
  return points[points.length - 1]
}

/**
 * Poloha prvku v rozvržení stránky vůči předkovi `root` – bez vlivu animací.
 * (getBoundingClientRect by započítal i posun z animace příjezdu bloku a čára by skákala.)
 */
export function layoutOffset(element: HTMLElement, root: HTMLElement | null): Point {
  let x = 0
  let y = 0
  let node: HTMLElement | null = element
  while (node && node !== root) {
    x += node.offsetLeft
    y += node.offsetTop
    node = node.offsetParent as HTMLElement | null
  }
  return { x, y }
}

/**
 * Uzly čáry podle bloků v kontejneru `root` (souřadnice vůči němu, seřazené shora dolů).
 * `root` musí být pozicovaný (position: relative), aby k němu vedl řetěz offsetParent.
 */
export function readStops(root: HTMLElement): Point[] {
  const width = root.clientWidth
  return [...root.querySelectorAll<HTMLElement>('[data-flow-stop]')]
    .map((element) => {
      const { x: left, y: top } = layoutOffset(element, root)
      const x = element.dataset.flowStop === 'right' ? left + element.offsetWidth + GAP : left - GAP
      return { x: clamp(x, EDGE, width - EDGE), y: top + element.offsetHeight / 2 }
    })
    .sort((a, b) => a.y - b.y)
}
