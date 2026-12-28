import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { ConfirmDialog } from './ConfirmDialog'

function Harness({
  busy = false,
  onConfirm = vi.fn(),
}: {
  busy?: boolean
  onConfirm?: () => void
}) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button onClick={() => setOpen(true)}>Otevřít</button>
      <ConfirmDialog
        open={open}
        title="Smazat projekt?"
        confirmLabel="Smazat"
        danger
        busy={busy}
        onConfirm={onConfirm}
        onCancel={() => setOpen(false)}
      >
        Projekt se trvale smaže.
      </ConfirmDialog>
    </>
  )
}

async function openDialog() {
  await userEvent.click(screen.getByRole('button', { name: 'Otevřít' }))
  return screen.getByRole('alertdialog')
}

describe('ConfirmDialog', () => {
  it('zavřený dialog se nevykreslí', () => {
    render(<Harness />)

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })

  it('má přístupný název, popis a je modální', async () => {
    render(<Harness />)

    const dialog = await openDialog()

    expect(dialog).toHaveAccessibleName('Smazat projekt?')
    expect(dialog).toHaveAccessibleDescription('Projekt se trvale smaže.')
    expect(dialog).toHaveAttribute('aria-modal', 'true')
  })

  it('překryje celou stránku, i když je uvnitř karty', async () => {
    const { container } = render(<Harness />)

    const dialog = await openDialog()

    expect(container).not.toContainElement(dialog)
    expect(document.body).toContainElement(dialog)
  })

  it('po otevření je fokus na bezpečné volbě Zrušit', async () => {
    render(<Harness />)

    await openDialog()

    expect(screen.getByRole('button', { name: 'Zrušit' })).toHaveFocus()
  })

  it('Zrušit zavře dialog a vrátí fokus na původní tlačítko', async () => {
    render(<Harness />)
    await openDialog()

    await userEvent.click(screen.getByRole('button', { name: 'Zrušit' }))

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Otevřít' })).toHaveFocus()
  })

  it('Escape dialog zavře', async () => {
    render(<Harness />)
    await openDialog()

    await userEvent.keyboard('{Escape}')

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })

  it('kliknutí mimo dialog ho zavře, kliknutí do dialogu ne', async () => {
    render(<Harness />)
    const dialog = await openDialog()

    fireEvent.mouseDown(dialog)
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()

    fireEvent.mouseDown(dialog.parentElement as HTMLElement)
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })

  it('překreslení stránky pod dialogem fokus nepřesune', async () => {
    const user = userEvent.setup()
    const { rerender } = render(<Harness />)
    await user.click(screen.getByRole('button', { name: 'Otevřít' }))
    await user.tab()
    expect(screen.getByRole('button', { name: 'Smazat' })).toHaveFocus()

    rerender(<Harness />)

    expect(screen.getByRole('button', { name: 'Smazat' })).toHaveFocus()
  })

  it('Tab zůstává uvnitř dialogu', async () => {
    render(<Harness />)
    await openDialog()
    const cancel = screen.getByRole('button', { name: 'Zrušit' })
    const confirm = screen.getByRole('button', { name: 'Smazat' })

    await userEvent.tab()
    expect(confirm).toHaveFocus()
    await userEvent.tab()
    expect(cancel).toHaveFocus()
    await userEvent.tab({ shift: true })
    expect(confirm).toHaveFocus()
  })

  it('potvrzení zavolá onConfirm', async () => {
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)
    await openDialog()

    await userEvent.click(screen.getByRole('button', { name: 'Smazat' }))

    expect(onConfirm).toHaveBeenCalledOnce()
  })

  it('během akce jsou tlačítka zablokovaná a Escape nezavře', async () => {
    render(<Harness busy />)
    await openDialog()

    expect(screen.getByRole('button', { name: 'Zrušit' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Smazat' })).toHaveAttribute('aria-busy', 'true')
    await userEvent.keyboard('{Escape}')
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
  })
})
