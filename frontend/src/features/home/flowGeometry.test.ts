import { afterEach, describe, expect, it } from 'vitest'

import { buildPath, layoutOffset, pointAtY, readStops } from './flowGeometry'

const POINTS = [
  { x: 100, y: 0 },
  { x: 500, y: 1000 },
  { x: 100, y: 2000 },
]

afterEach(() => {
  document.body.innerHTML = ''
})

describe('spojovací čára', () => {
  it('cesta začíná v prvním bodě a do každého dalšího vede křivkou', () => {
    const d = buildPath(POINTS)
    expect(d.startsWith('M 100 0')).toBe(true)
    expect(d.match(/ C /g)).toHaveLength(2)
    expect(d.endsWith('100 2000')).toBe(true)
    expect(buildPath([])).toBe('')
  })

  it('v uzlech prochází přesně bloky, mezi nimi plynule přechází', () => {
    expect(pointAtY(POINTS, 0)).toEqual({ x: 100, y: 0 })
    expect(pointAtY(POINTS, 1000).x).toBeCloseTo(500)
    expect(pointAtY(POINTS, 500).x).toBeCloseTo(300, 0)
    expect(pointAtY(POINTS, 1500).x).toBeCloseTo(300, 0)
  })

  it('mimo rozsah zůstane v prvním nebo posledním uzlu', () => {
    expect(pointAtY(POINTS, -50)).toEqual(POINTS[0])
    expect(pointAtY(POINTS, 9999)).toEqual(POINTS[2])
  })

  it('uzly čte z rozvržení bloků s data-flow-stop – vlevo nebo vpravo od bloku', () => {
    document.body.innerHTML = `
      <main id="root">
        <div data-flow-stop="right" id="b"></div>
        <div data-flow-stop="left" id="a"></div>
      </main>`
    const root = document.getElementById('root')!
    const layout = (element: HTMLElement, values: Record<string, unknown>) => {
      for (const [name, value] of Object.entries(values)) {
        Object.defineProperty(element, name, { configurable: true, value })
      }
    }
    layout(root, { clientWidth: 1000 })
    const box = { offsetParent: root, offsetLeft: 200, offsetWidth: 400, offsetHeight: 100 }
    layout(document.getElementById('a')!, { ...box, offsetTop: 100 })
    layout(document.getElementById('b')!, { ...box, offsetTop: 500 })

    const stops = readStops(root)

    expect(stops.map((stop) => stop.y)).toEqual([150, 550])
    expect(stops[0].x).toBeLessThan(200)
    expect(stops[1].x).toBeGreaterThan(600)
  })

  it('polohu bere z rozvržení – posun z animace (transform) ji neovlivní', () => {
    document.body.innerHTML = `<main id="root"><div id="block" style="transform: translateY(70px)"></div></main>`
    const root = document.getElementById('root')!
    const block = document.getElementById('block')!
    Object.defineProperty(block, 'offsetParent', { value: root })
    Object.defineProperty(block, 'offsetTop', { value: 300 })
    Object.defineProperty(block, 'offsetLeft', { value: 40 })

    expect(layoutOffset(block, root)).toEqual({ x: 40, y: 300 })
  })
})
