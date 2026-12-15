import { Link } from 'react-router-dom'

import { AuthCard } from '../components/AuthCard'

/**
 * The register form links here. The Terms and Privacy Policy are drafted in Phase 2 and must be
 * reviewed by a qualified lawyer before launch. Until then this page says so plainly instead of
 * pretending a policy exists.
 */
export function LegalPlaceholderPage({ title }: { title: string }) {
  return (
    <AuthCard title={title}>
      <p>This document has not been published yet. It is being drafted and will be reviewed before launch.</p>
      <Link to="/register" className="btn btn-outline-primary w-100">
        Back
      </Link>
    </AuthCard>
  )
}
