import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { AsyncView, ConfirmDialog } from './ui'

function Harness({ onConfirm = vi.fn(), onCancel = vi.fn(), open = true }: { onConfirm?: () => void; onCancel?: () => void; open?: boolean }) {
  return (
    <>
      <button>opener</button>
      <ConfirmDialog open={open} title="Sure?" confirmLabel="Yes" onConfirm={onConfirm} onCancel={onCancel}>
        <p>Details</p>
      </ConfirmDialog>
    </>
  )
}

describe('ConfirmDialog', () => {
  it('is an accessible modal dialog with a title', () => {
    render(<Harness />)
    const dialog = screen.getByRole('dialog', { name: 'Sure?' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
  })

  it('renders nothing when closed', () => {
    render(<Harness open={false} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('moves focus inside, keeps Tab inside, and cancels on Escape', async () => {
    const onCancel = vi.fn()
    const user = userEvent.setup()
    render(<Harness onCancel={onCancel} />)
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Yes' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus() // wrapped, not escaped to the page
    await user.keyboard('{Escape}')
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('does not close on Escape while busy', async () => {
    const onCancel = vi.fn()
    const user = userEvent.setup()
    render(
      <ConfirmDialog open title="Wait" confirmLabel="Go" busy onConfirm={vi.fn()} onCancel={onCancel}>
        x
      </ConfirmDialog>,
    )
    await user.keyboard('{Escape}')
    expect(onCancel).not.toHaveBeenCalled()
  })
})

describe('AsyncView', () => {
  it('shows loading, error with retry, or the content', async () => {
    const retry = vi.fn()
    const user = userEvent.setup()
    const { rerender } = render(<AsyncView loading error={null}>content</AsyncView>)
    expect(screen.getByRole('status')).toBeInTheDocument()
    rerender(<AsyncView loading={false} error="Broke" onRetry={retry}>content</AsyncView>)
    expect(screen.getByRole('alert')).toHaveTextContent('Broke')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(retry).toHaveBeenCalled()
    rerender(<AsyncView loading={false} error={null}>content</AsyncView>)
    expect(screen.getByText('content')).toBeInTheDocument()
  })
})
