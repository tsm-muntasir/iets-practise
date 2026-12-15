import { ABOUT_PARAGRAPHS, AFFILIATION_NOTICE } from '../../content/marketing'
import { PageIntro } from './parts'

export function AboutPage() {
  return (
    <>
      <PageIntro title="About SpeakMaster AI" />
      <section className="container pb-5">
        <div className="col-lg-8 px-0">
          {ABOUT_PARAGRAPHS.map((p) => (
            <p key={p}>{p}</p>
          ))}
          <p className="small text-muted-sm">{AFFILIATION_NOTICE}</p>
        </div>
      </section>
    </>
  )
}
