import type { ReactNode } from 'react'

import type { Feature } from '../../content/marketing'

export function FeatureCard({ feature, headingLevel = 3 }: { feature: Feature; headingLevel?: 2 | 3 }) {
  // The page chooses the level, so the heading outline never skips a level.
  const Heading = headingLevel === 2 ? 'h2' : 'h3'
  return (
    <article className="feature-card h-100">
      <div className="d-flex align-items-start justify-content-between gap-2 mb-2">
        <Heading className="h6 mb-0">{feature.title}</Heading>
        <span className={`badge ${feature.status === 'available' ? 'text-bg-success' : 'text-bg-light border'}`}>
          {feature.status === 'available' ? 'Available' : 'Coming soon'}
        </span>
      </div>
      <p className="text-muted-sm mb-0">{feature.body}</p>
    </article>
  )
}

export function PageIntro({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section className="page-intro">
      <div className="container py-5">
        <h1 className="h2 sm-heading mb-2">{title}</h1>
        {children && <p className="lead text-muted-sm mb-0 col-lg-8 px-0">{children}</p>}
      </div>
    </section>
  )
}
