import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import '../styles/auth.css'

interface AuthCardProps {
  title: string
  subtitle?: string
  children: ReactNode
}

export function AuthCard({ title, subtitle, children }: AuthCardProps) {
  return (
    <div className="auth-shell">
      <Link to="/login" className="auth-brand">
        <span className="auth-brand-mark" aria-hidden="true" />
        SpeakMaster AI
      </Link>
      <div className="auth-card">
        <h1>{title}</h1>
        {subtitle && <p className="text-muted-sm mb-4">{subtitle}</p>}
        {children}
      </div>
      <p className="auth-footnote">
        SpeakMaster AI gives AI-generated practice estimates. They are not official IELTS scores, and the service is not
        affiliated with or endorsed by IELTS.
      </p>
    </div>
  )
}
