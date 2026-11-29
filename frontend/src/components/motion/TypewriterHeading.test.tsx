import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { TypewriterHeading } from './TypewriterHeading'

const LINES = [{ text: 'Ahoj' }, { text: 'světe', className: 'text-gradient' }]

function visibleText(container: HTMLElement) {
  const visual = container.querySelector('[aria-hidden="true"]')!
  // Viditelný je text mimo neviditelné zbytky řádků.
  return [...visual.children]
    .map((line) =>
      line.firstChild?.nodeType === Node.TEXT_NODE ? line.firstChild.textContent : '',
    )
    .join('|')
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('TypewriterHeading', () => {
  it('čtečce obrazovky dá celý nadpis hned od začátku', () => {
    render(<TypewriterHeading lines={LINES} />)

    expect(screen.getByRole('heading', { level: 1, name: 'Ahoj světe' })).toBeInTheDocument()
  })

  it('píše text postupně a nakonec ho zobrazí celý', () => {
    const { container } = render(
      <TypewriterHeading lines={LINES} startDelay={100} charDelay={10} />,
    )
    expect(visibleText(container)).toBe('|')

    act(() => vi.advanceTimersByTime(100))
    expect(visibleText(container)).toBe('A|')

    // Každý další znak se naplánuje až po překreslení – čas se posouvá po krocích.
    for (let step = 0; step < 50; step++) act(() => vi.advanceTimersByTime(100))
    expect(visibleText(container)).toBe('Ahoj|světe')
  })

  it('celý text je v DOM od začátku, takže se stránka při psaní nehýbe', () => {
    const { container } = render(<TypewriterHeading lines={LINES} />)

    expect(container.querySelector('[aria-hidden="true"]')).toHaveTextContent('Ahojsvěte')
  })

  it('řádek si nechá vlastní třídu (barevný přechod)', () => {
    const { container } = render(<TypewriterHeading lines={LINES} />)

    const rows = container.querySelector('[aria-hidden="true"]')!.children
    expect(rows[0]).not.toHaveClass('text-gradient')
    expect(rows[1]).toHaveClass('text-gradient')
  })

  it('při „Omezit pohyb“ ukáže celý text hned', () => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('reduce'),
      addEventListener: () => {},
      removeEventListener: () => {},
    }))
    const { container } = render(<TypewriterHeading lines={LINES} />)

    expect(visibleText(container)).toBe('Ahoj|světe')
  })
})
