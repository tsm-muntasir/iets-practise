import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import { renderAt } from '../../test/helpers'
import { PublicLayout } from '../../layouts/PublicLayout'
import { AboutPage } from './AboutPage'
import { FeaturesPage } from './FeaturesPage'
import { HomePage } from './HomePage'
import { IeltsPage } from './IeltsPage'

vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ status: 'anonymous' }) }))

const renderPublic = (path: string) =>
  renderAt(
    path,
    <Route element={<PublicLayout />}>
      <Route path="/" element={<HomePage />} />
      <Route path="/features" element={<FeaturesPage />} />
      <Route path="/ielts" element={<IeltsPage />} />
      <Route path="/about" element={<AboutPage />} />
    </Route>,
  )

describe('public pages', () => {
  it('has the main navigation, the sign-up call to action and the score disclaimer on every page', () => {
    renderPublic('/')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    for (const label of ['Features', 'IELTS preparation', 'Pricing', 'About', 'Contact']) {
      expect(nav).toHaveTextContent(label)
    }
    const starts = screen.getAllByRole('link', { name: 'Get started' })
    expect(starts.length).toBeGreaterThan(0)
    for (const link of starts) expect(link).toHaveAttribute('href', '/register')
    expect(screen.getAllByText(/not an official IELTS score/).length).toBeGreaterThan(0)
    expect(screen.getByText(/not affiliated with/)).toBeInTheDocument()
  })

  it('links to all four draft legal documents from the footer', () => {
    renderPublic('/about')
    for (const name of ['Terms of Service', 'Privacy Policy', 'Cookie Policy', 'Data Retention Policy']) {
      expect(screen.getByRole('link', { name })).toBeInTheDocument()
    }
  })

  it('says which features exist today and which are coming', () => {
    renderPublic('/features')
    expect(screen.getAllByText('Coming soon').length).toBeGreaterThan(3)
    expect(screen.getAllByText('Available').length).toBe(2)
  })

  it('explains the three parts, four criteria and how scoring is limited', () => {
    renderPublic('/ielts')
    for (const text of ['Part 1', 'Part 2', 'Part 3', 'Fluency and coherence', 'Pronunciation']) {
      expect(screen.getAllByText(new RegExp(text)).length).toBeGreaterThan(0)
    }
    expect(screen.getByText(/does not predict your test band/)).toBeInTheDocument()
  })
})
