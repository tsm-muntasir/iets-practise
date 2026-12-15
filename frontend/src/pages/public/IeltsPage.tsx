import { Link } from 'react-router-dom'

import { AFFILIATION_NOTICE, IELTS_CRITERIA, IELTS_PARTS, SCORE_DISCLAIMER, SCORING_HONESTY } from '../../content/marketing'
import { PageIntro } from './parts'

export function IeltsPage() {
  return (
    <>
      <PageIntro title="IELTS Speaking preparation">
        Practise the three parts of the test, then see which of the four criteria to work on.
      </PageIntro>
      <section className="container pb-4" aria-labelledby="parts">
        <h2 id="parts" className="h4 mb-3">The three parts</h2>
        <div className="row g-3">
          {IELTS_PARTS.map((p) => (
            <div key={p.part} className="col-md-4">
              <article className="feature-card h-100">
                <p className="small text-uppercase fw-semibold text-muted-sm mb-1">{p.part}</p>
                <h3 className="h6">{p.title}</h3>
                <p className="text-muted-sm mb-0">{p.body}</p>
              </article>
            </div>
          ))}
        </div>
      </section>
      <section className="container py-4" aria-labelledby="criteria">
        <h2 id="criteria" className="h4 mb-3">The four criteria</h2>
        <dl className="row">
          {IELTS_CRITERIA.map((c) => (
            <div key={c.name} className="col-md-6 mb-3">
              <dt>{c.name}</dt>
              <dd className="text-muted-sm mb-0">{c.body}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="band-section py-5" aria-labelledby="honest">
        <div className="container">
          <h2 id="honest" className="h4 mb-3">How we score, and what that means</h2>
          <p className="fw-semibold">{SCORE_DISCLAIMER}</p>
          <ul>
            {SCORING_HONESTY.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <p className="small text-muted-sm mb-0">{AFFILIATION_NOTICE}</p>
        </div>
      </section>
      <section className="container py-5 text-center">
        <p className="text-muted-sm">The mock test is being built. You can create an account now and set up your plan.</p>
        <Link to="/register" className="btn btn-primary">Get started</Link>
      </section>
    </>
  )
}
