import { Link } from 'react-router-dom'

import { AuthCard } from '../components/AuthCard'

export function NotFoundPage() {
  return (
    <AuthCard title="Page not found" subtitle="The page you are looking for does not exist or has moved.">
      <Link to="/" className="btn btn-primary w-100">
        Go to the start
      </Link>
    </AuthCard>
  )
}
