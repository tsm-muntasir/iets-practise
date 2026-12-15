import { Link } from 'react-router-dom'

import { FEATURES, HOW_IT_WORKS, SCORE_DISCLAIMER } from '../../content/marketing'
import { FeatureCard } from './parts'

export function HomePage() {
  return (
    <>
      <section className="hero">
        <div className="container py-5">
          <div className="row align-items-center g-5 py-lg-4">
            <div className="col-lg-7">
              <h1 className="display-5 fw-bold sm-heading">Practise speaking English with a tutor that is always there.</h1>
              <p className="lead text-muted-sm my-4">
                Rehearse the IELTS Speaking test, hold real conversations, and see exactly what to fix, with feedback that quotes your own words.
              </p>
              <div className="d-flex flex-wrap gap-2">
                <Link to="/register" className="btn btn-primary btn-lg">
                  Create a free account
                </Link>
                <Link to="/features" className="btn btn-outline-primary btn-lg">
                  See what is included
                </Link>
              </div>
              <p className="small text-muted-sm mt-3 mb-0">{SCORE_DISCLAIMER}</p>
            </div>
            <div className="col-lg-5">
              <div className="hero-panel" aria-hidden="true">
                <p className="small text-uppercase fw-semibold mb-2">Part 2 cue card</p>
                <p className="fw-semibold mb-2">Describe a person who has influenced your life.</p>
                <ul className="small mb-3">
                  <li>who this person is</li>
                  <li>how you know them</li>
                  <li>what qualities they have</li>
                </ul>
                <p className="small mb-0">…and explain why they have influenced you.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="container py-5" aria-labelledby="how">
        <h2 id="how" className="h3 mb-4">How it works</h2>
        <ol className="row g-4 list-unstyled">
          {HOW_IT_WORKS.map((s, i) => (
            <li key={s.title} className="col-md-6 col-lg-3">
              <div className="step-number" aria-hidden="true">{i + 1}</div>
              <h3 className="h6">{s.title}</h3>
              <p className="text-muted-sm mb-0">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="band-section py-5" aria-labelledby="what">
        <div className="container">
          <h2 id="what" className="h3 mb-2">What you get</h2>
          <p className="text-muted-sm mb-4">The product is being built in stages. Each item below says whether you can use it today.</p>
          <div className="row g-3">
            {FEATURES.slice(0, 6).map((f) => (
              <div key={f.title} className="col-md-6 col-lg-4">
                <FeatureCard feature={f} />
              </div>
            ))}
          </div>
          <p className="mt-4 mb-0"><Link to="/features">All features</Link></p>
        </div>
      </section>

      <section className="container py-5 text-center">
        <h2 className="h3">Start with your goal</h2>
        <p className="text-muted-sm">Tell us your level and target. It takes about two minutes.</p>
        <Link to="/register" className="btn btn-primary btn-lg">Get started</Link>
      </section>
    </>
  )
}
