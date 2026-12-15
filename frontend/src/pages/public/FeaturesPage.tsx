import { Link } from 'react-router-dom'

import { FEATURES } from '../../content/marketing'
import { FeatureCard, PageIntro } from './parts'

export function FeaturesPage() {
  return (
    <>
      <PageIntro title="Features">
        Everything is built around speaking. Items marked coming soon are not available yet.
      </PageIntro>
      <section className="container pb-5">
        <div className="row g-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="col-md-6">
              <FeatureCard feature={f} headingLevel={2} />
            </div>
          ))}
        </div>
        <p className="mt-4">
          <Link to="/pricing">See plans</Link>
        </p>
      </section>
    </>
  )
}
