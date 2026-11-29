import { fireEvent, render, screen } from '@testing-library/react'
import type { FormEvent } from 'react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { cn } from '../../lib/cn'
import { Alert } from './Alert'
import { Badge } from './Badge'
import { Button } from './Button'
import { buttonClasses } from './buttonStyles'
import { Card } from './Card'
import { EmptyState } from './EmptyState'
import { FormField } from './FormField'
import { Input } from './Input'
import { Spinner } from './Spinner'

describe('Button', () => {
  it.each([
    ['primary', 'bg-primary'],
    ['secondary', 'bg-surface-raised/70'],
    ['danger', 'text-danger'],
    ['ghost', 'text-link'],
  ] as const)('varianta %s má třídu %s', (variant, className) => {
    render(<Button variant={variant}>Akce</Button>)

    expect(screen.getByRole('button', { name: 'Akce' })).toHaveClass(className)
  })

  it('výchozí typ je "button", aby neodesílal formulář', () => {
    const onSubmit = vi.fn((event: FormEvent) => event.preventDefault())
    render(
      <form onSubmit={onSubmit}>
        <Button>Klik</Button>
        <Button type="submit">Odeslat</Button>
      </form>,
    )

    expect(screen.getByRole('button', { name: 'Klik' })).toHaveAttribute('type', 'button')
    expect(screen.getByRole('button', { name: 'Odeslat' })).toHaveAttribute('type', 'submit')
  })

  it('volá onClick', async () => {
    const onClick = vi.fn()
    render(<Button onClick={onClick}>Klik</Button>)

    await userEvent.click(screen.getByRole('button'))

    expect(onClick).toHaveBeenCalledOnce()
  })

  it('ve stavu loading je zablokované, má aria-busy a kolečko', async () => {
    const onClick = vi.fn()
    render(
      <Button loading onClick={onClick}>
        Ukládám…
      </Button>,
    )
    const button = screen.getByRole('button', { name: /Ukládám/ })

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    // Kolečko je jen dekorace – název tlačítka zůstává čitelný pro čtečky.
    expect(button).toHaveAccessibleName('Ukládám…')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    await userEvent.click(button)
    expect(onClick).not.toHaveBeenCalled()
  })

  it('zakázané tlačítko nereaguje', async () => {
    const onClick = vi.fn()
    render(
      <Button disabled onClick={onClick}>
        Ne
      </Button>,
    )

    await userEvent.click(screen.getByRole('button'))

    expect(onClick).not.toHaveBeenCalled()
    expect(screen.getByRole('button')).not.toHaveAttribute('aria-busy')
  })

  it('velikost sm a vlastní třída', () => {
    render(
      <Button size="sm" className="w-full">
        Malé
      </Button>,
    )

    expect(screen.getByRole('button')).toHaveClass('text-sm', 'w-full')
  })

  it('buttonClasses jde použít pro odkaz', () => {
    expect(buttonClasses('secondary', 'sm')).toContain('border-border')
    expect(buttonClasses()).toContain('bg-primary')
  })
})

describe('Input a FormField', () => {
  it('popisek je propojený s polem', () => {
    render(<FormField label="E-mail" />)

    expect(screen.getByLabelText('E-mail')).toBeInstanceOf(HTMLInputElement)
  })

  it('nápověda je přístupný popis pole', () => {
    render(<FormField label="Heslo" hint="Alespoň 8 znaků." />)

    const input = screen.getByLabelText('Heslo')
    expect(input).toHaveAccessibleDescription('Alespoň 8 znaků.')
    expect(input).not.toHaveAttribute('aria-invalid')
  })

  it('chyba nahradí nápovědu a označí pole jako neplatné', () => {
    render(<FormField label="Heslo" hint="Alespoň 8 znaků." error="Heslo je krátké." />)

    const input = screen.getByLabelText('Heslo')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription('Heslo je krátké.')
    expect(input).toHaveClass('border-danger')
    expect(screen.queryByText('Alespoň 8 znaků.')).not.toBeInTheDocument()
  })

  it('vlastní id se použije pro propojení', () => {
    render(<FormField id="muj-email" label="E-mail" error="Chyba" />)

    expect(screen.getByLabelText('E-mail')).toHaveAttribute('id', 'muj-email')
    expect(screen.getByText('Chyba')).toHaveAttribute('id', 'muj-email-error')
  })

  it('dvě pole na stránce mají různá id', () => {
    render(
      <>
        <FormField label="První" />
        <FormField label="Druhé" />
      </>,
    )

    expect(screen.getByLabelText('První').id).not.toBe(screen.getByLabelText('Druhé').id)
  })

  it('předá vlastnosti inputu a umožní psaní', async () => {
    const onChange = vi.fn()
    render(<FormField label="Jméno" name="jmeno" placeholder="jan" onChange={onChange} />)
    const input = screen.getByLabelText('Jméno')

    await userEvent.type(input, 'eva')

    expect(input).toHaveAttribute('name', 'jmeno')
    expect(input).toHaveAttribute('placeholder', 'jan')
    expect(onChange).toHaveBeenCalledTimes(3)
  })

  it('Input bez chyby nemá aria-invalid', () => {
    render(<Input aria-label="pole" />)

    expect(screen.getByLabelText('pole')).not.toHaveAttribute('aria-invalid')
    expect(screen.getByLabelText('pole')).toHaveClass('border-border')
  })
})

describe('Alert', () => {
  it('chyba má role="alert" a nadpis', () => {
    render(
      <Alert variant="error" title="Chyba">
        Něco se pokazilo.
      </Alert>,
    )

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Chyba')
    expect(alert).toHaveTextContent('Něco se pokazilo.')
    expect(alert).toHaveClass('bg-danger-bg')
  })

  it.each(['success', 'info'] as const)('%s má role="status"', (variant) => {
    render(<Alert variant={variant}>Hotovo</Alert>)

    expect(screen.getByRole('status')).toHaveTextContent('Hotovo')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('Spinner', () => {
  it('má text pro čtečky a skrytou grafiku', () => {
    const { container } = render(<Spinner label="Načítám projekty…" />)

    expect(screen.getByRole('status')).toHaveTextContent('Načítám projekty…')
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })

  it('dekorativní varianta nemá text ani roli', () => {
    const { container } = render(<Spinner decorative />)

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(container.firstChild).toHaveAttribute('aria-hidden', 'true')
  })

  it('výchozí text je Načítání…', () => {
    render(<Spinner />)

    expect(screen.getByRole('status')).toHaveTextContent('Načítání…')
  })
})

describe('Badge, Card, EmptyState', () => {
  it.each([
    ['neutral', 'text-fg-muted'],
    ['primary', 'text-link'],
    ['success', 'text-success'],
    ['danger', 'text-danger'],
  ] as const)('Badge %s', (variant, className) => {
    render(<Badge variant={variant}>MIT</Badge>)

    expect(screen.getByText('MIT')).toHaveClass(className)
  })

  it('Card vykreslí zvolený element a interaktivní styl', () => {
    render(
      <ul>
        <Card as="li" interactive>
          Obsah
        </Card>
      </ul>,
    )

    const card = screen.getByRole('listitem')
    expect(card).toHaveTextContent('Obsah')
    expect(card).toHaveClass('hover:-translate-y-0.5')
  })

  it('interaktivní karta si pamatuje polohu kurzoru pro světelný efekt', () => {
    render(
      <Card interactive data-testid="karta">
        Obsah
      </Card>,
    )
    const card = screen.getByTestId('karta')
    card.getBoundingClientRect = () => ({ left: 10, top: 20 }) as DOMRect

    fireEvent.pointerMove(card, { clientX: 110, clientY: 70 })

    expect(card.style.getPropertyValue('--mx')).toBe('100px')
    expect(card.style.getPropertyValue('--my')).toBe('50px')
  })

  it('obyčejná karta polohu kurzoru nesleduje', () => {
    render(<Card data-testid="karta">Obsah</Card>)
    const card = screen.getByTestId('karta')

    fireEvent.pointerMove(card, { clientX: 110, clientY: 70 })

    expect(card.style.getPropertyValue('--mx')).toBe('')
  })

  it('EmptyState ukáže nadpis, popis a akci', async () => {
    const onClick = vi.fn()
    render(
      <EmptyState
        icon="📦"
        title="Zatím nic"
        description="Přidejte první projekt."
        action={<Button onClick={onClick}>Přidat</Button>}
      />,
    )

    expect(screen.getByRole('heading', { name: 'Zatím nic' })).toBeInTheDocument()
    expect(screen.getByText('Přidejte první projekt.')).toBeInTheDocument()
    expect(screen.getByText('📦')).toHaveAttribute('aria-hidden', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Přidat' }))
    expect(onClick).toHaveBeenCalledOnce()
  })
})

describe('cn', () => {
  it('spojí třídy a vynechá prázdné', () => {
    expect(cn('a', false, null, undefined, '', 'b')).toBe('a b')
  })
})
