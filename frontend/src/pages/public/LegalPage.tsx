import { Link } from 'react-router-dom'

import { DRAFT_BANNER, LEGAL_DOCUMENTS, LEGAL_VERSION, findLegalDocument, placeholdersIn, type LegalDocument } from '../../content/legal'
import { PageIntro } from './parts'

export function LegalPage({ slug }: { slug: LegalDocument['slug'] }) {
  const doc = findLegalDocument(slug)
  if (!doc) return null
  const open = placeholdersIn(doc).length
  return (
    <>
      <PageIntro title={doc.title}>{doc.summary}</PageIntro>
      <section className="container pb-5">
        <div className="col-lg-8 px-0">
          <div className="alert alert-warning" role="note">
            <p className="fw-semibold mb-1">Draft, not in force</p>
            <p className="mb-1">{DRAFT_BANNER}</p>
            <p className="small mb-0">Version {LEGAL_VERSION}. {open} items in [square brackets] are still to be completed.</p>
          </div>
          {doc.sections.map((s) => (
            <section key={s.heading} className="legal-section" aria-labelledby={`h-${s.heading}`}>
              <h2 id={`h-${s.heading}`} className="h5">{s.heading}</h2>
              {s.paragraphs?.map((p) => <p key={p}>{p}</p>)}
              {s.bullets && (
                <ul>
                  {s.bullets.map((b) => <li key={b}>{b}</li>)}
                </ul>
              )}
            </section>
          ))}
          <hr />
          <p className="small">
            Other documents:{' '}
            {LEGAL_DOCUMENTS.filter((d) => d.slug !== slug).map((d, i, all) => (
              <span key={d.slug}>
                <Link to={d.slug === 'retention' ? '/data-retention' : `/${d.slug}`}>{d.title}</Link>
                {i < all.length - 1 ? ', ' : ''}
              </span>
            ))}
          </p>
        </div>
      </section>
    </>
  )
}
