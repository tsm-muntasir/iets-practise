import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { renderAt } from '../../test/helpers'
import { LegalPage } from './LegalPage'

describe('LegalPage', () => {
  it.each([
    ['terms', 'Terms of Service'],
    ['privacy', 'Privacy Policy'],
    ['cookies', 'Cookie Policy'],
    ['retention', 'Data Retention Policy'],
  ] as const)('shows %s clearly as a draft that is not in force', (slug, title) => {
    renderAt(`/x`, <Route path="/x" element={<LegalPage slug={slug} />} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(title)
    expect(screen.getByRole('note')).toHaveTextContent('Draft, not in force')
    expect(screen.getByRole('note')).toHaveTextContent('not been reviewed by a lawyer')
    expect(screen.getByRole('note')).toHaveTextContent('still to be completed')
  })
})
